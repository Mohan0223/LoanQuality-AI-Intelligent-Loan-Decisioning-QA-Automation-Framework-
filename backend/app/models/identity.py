"""Identity, RBAC, and token persistence; authentication behavior is Phase 3."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.common import CreatedTimestamp, UpdatedTimestamp, UUIDPrimaryKey


class User(UUIDPrimaryKey, UpdatedTimestamp, Base):
    """A normalized account record; no password hashing or login is implemented here."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "email = lower(btrim(email)) AND char_length(email) > 0 AND email !~ '[[:space:]]'",
            name="email_normalized",
        ),
        CheckConstraint("char_length(btrim(full_name)) > 0", name="full_name_nonblank"),
        CheckConstraint("char_length(btrim(password_hash)) > 0", name="password_hash_nonblank"),
        CheckConstraint("security_version >= 1", name="security_version_positive"),
    )

    email: Mapped[str] = mapped_column(String(254), unique=True)
    full_name: Mapped[str] = mapped_column(String(150))
    password_hash: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    email_verified: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    security_version: Mapped[int] = mapped_column(Integer, default=1, server_default=text("1"))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    privacy_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Role(UUIDPrimaryKey, CreatedTimestamp, Base):
    """One of the five reviewed base roles; role membership alone grants no override."""

    __tablename__ = "roles"
    __table_args__ = (
        CheckConstraint(
            "code IN ('APPLICANT', 'LOAN_OFFICER', 'RISK_ANALYST', 'ADMINISTRATOR', 'QA_ENGINEER')",
            name="code_allowed",
        ),
    )

    code: Mapped[str] = mapped_column(String(50), unique=True)
    description: Mapped[str | None] = mapped_column(Text)


class Permission(UUIDPrimaryKey, CreatedTimestamp, Base):
    """A uniquely named backend action permission, populated by reviewed seeds."""

    __tablename__ = "permissions"
    __table_args__ = (CheckConstraint("char_length(btrim(code)) > 0", name="code_nonblank"),)

    code: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str | None] = mapped_column(Text)


class UserRole(Base):
    """Auditable base-role assignment, unique per user and role."""

    __tablename__ = "user_roles"

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), primary_key=True
    )
    role_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("roles.id", ondelete="RESTRICT"),
        primary_key=True,
        index=True,
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    assigned_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )


class RolePermission(Base):
    """A composite-key role-to-permission association."""

    __tablename__ = "role_permissions"

    role_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("roles.id", ondelete="RESTRICT"), primary_key=True
    )
    permission_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("permissions.id", ondelete="RESTRICT"),
        primary_key=True,
        index=True,
    )


class SessionFamily(UUIDPrimaryKey, CreatedTimestamp, Base):
    """Authoritative revocation scope for future access/refresh credentials."""

    __tablename__ = "session_families"
    __table_args__ = (
        CheckConstraint("issued_security_version >= 1", name="security_version_positive"),
        CheckConstraint("csrf_token_hash ~ '^[0-9a-f]{64}$'", name="csrf_hash_format"),
        CheckConstraint("expires_at > created_at", name="expiry_after_creation"),
        CheckConstraint("revoked_at IS NULL OR revoked_at >= created_at", name="revocation_time"),
        Index("ix_session_families_user_revoked", "user_id", "revoked_at"),
        Index("ix_session_families_expiry", "expires_at"),
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    issued_security_version: Mapped[int] = mapped_column(Integer)
    csrf_token_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RefreshToken(UUIDPrimaryKey, CreatedTimestamp, Base):
    """Persist only a digest and lifecycle facts for a future rotating refresh token."""

    __tablename__ = "refresh_tokens"
    __table_args__ = (
        CheckConstraint("token_hash ~ '^[0-9a-f]{64}$'", name="token_hash_format"),
        CheckConstraint("expires_at > created_at", name="expiry_after_creation"),
        CheckConstraint(
            "consumed_at IS NULL OR consumed_at >= created_at", name="consumption_time"
        ),
        CheckConstraint("revoked_at IS NULL OR revoked_at >= created_at", name="revocation_time"),
    )

    token_family_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("session_families.id", ondelete="RESTRICT"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AccountToken(UUIDPrimaryKey, CreatedTimestamp, Base):
    """Single-purpose account-token facts; consumption behavior is Phase 3."""

    __tablename__ = "account_tokens"
    __table_args__ = (
        CheckConstraint(
            "token_purpose IN ('VERIFY_EMAIL', 'RESET_PASSWORD')", name="token_purpose_allowed"
        ),
        CheckConstraint("token_hash ~ '^[0-9a-f]{64}$'", name="token_hash_format"),
        CheckConstraint("expires_at > created_at", name="expiry_after_creation"),
        CheckConstraint("used_at IS NULL OR used_at >= created_at", name="usage_time"),
        CheckConstraint("issued_security_version >= 1", name="security_version_positive"),
        CheckConstraint("revoked_at IS NULL OR revoked_at >= created_at", name="revocation_time"),
        Index("ix_account_tokens_user_purpose", "user_id", "token_purpose"),
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    token_purpose: Mapped[str] = mapped_column(String(32))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    issued_security_version: Mapped[int] = mapped_column(
        Integer, default=1, server_default=text("1")
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
