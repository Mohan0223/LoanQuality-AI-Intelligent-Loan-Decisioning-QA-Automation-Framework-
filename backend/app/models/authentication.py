"""Shared rate counters and the encrypted, locally delivered notification outbox."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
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
from app.models.common import UpdatedTimestamp, UUIDPrimaryKey


class AuthRateLimit(Base):
    """Persist only HMAC bucket identifiers, never attempted addresses or IPs."""

    __tablename__ = "auth_rate_limits"
    __table_args__ = (
        CheckConstraint("bucket_key ~ '^[0-9a-f]{64}$'", name="bucket_key_format"),
        CheckConstraint("attempt_count >= 1", name="attempt_count_positive"),
        Index("ix_auth_rate_limits_expiry", "window_expires_at"),
    )

    bucket_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    attempt_count: Mapped[int] = mapped_column(Integer)
    window_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Notification(UUIDPrimaryKey, UpdatedTimestamp, Base):
    """Durable encrypted delivery; the dispatcher clears ciphertext after delivery."""

    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(
            "template IN ('VERIFY_EMAIL', 'RESET_PASSWORD', 'REVIEW_OUTCOME', "
            "'REVIEW_EVIDENCE_REQUEST')",
            name="template_allowed",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'SENDING', 'SENT', 'FAILED')", name="status_allowed"
        ),
        CheckConstraint("attempts >= 0", name="attempts_nonnegative"),
        Index("ix_notifications_delivery", "status", "next_attempt_at"),
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    recipient: Mapped[str] = mapped_column(String(254))
    template: Mapped[str] = mapped_column(String(32))
    dedup_key: Mapped[str] = mapped_column(String(128), unique=True)
    payload_encrypted: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="PENDING", server_default="PENDING")
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    claim_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_code: Mapped[str | None] = mapped_column(String(64))
