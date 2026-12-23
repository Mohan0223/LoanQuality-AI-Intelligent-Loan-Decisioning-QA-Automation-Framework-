"""Private synthetic evidence and fenced mock-verification operation records."""

from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.common import CreatedTimestamp, UpdatedTimestamp, UUIDPrimaryKey

KYC_STATES_SQL = (
    "'NOT_SUBMITTED','PENDING','VERIFIED','FAILED','EXPIRED','MANUAL_REVIEW','SERVICE_UNAVAILABLE'"
)
DOCUMENT_TYPES_SQL = (
    "'SYNTHETIC_IDENTITY','MOCK_PAN','ADDRESS_PROOF','INCOME_PROOF','EMPLOYMENT_PROOF'"
)


class KycCase(UpdatedTimestamp, Base):
    __tablename__ = "kyc_cases"
    __table_args__ = (
        CheckConstraint("row_version >= 1", name="revision_positive"),
        CheckConstraint("evidence_version >= 0", name="evidence_nonnegative"),
        CheckConstraint(f"status IN ({KYC_STATES_SQL})", name="status_allowed"),
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("loan_applications.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    row_version: Mapped[int] = mapped_column(Integer, default=1, server_default=text("1"))
    evidence_version: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    status: Mapped[str] = mapped_column(
        String(24), default="NOT_SUBMITTED", server_default=text("'NOT_SUBMITTED'")
    )


class KycDocument(UUIDPrimaryKey, CreatedTimestamp, Base):
    __tablename__ = "kyc_documents"
    __table_args__ = (
        UniqueConstraint("application_id", "version"),
        CheckConstraint(f"document_type IN ({DOCUMENT_TYPES_SQL})", name="type_allowed"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("format IN ('pdf','png','jpeg')", name="format_allowed"),
        CheckConstraint("size_bytes BETWEEN 1 AND 10485760", name="size_bounds"),
        CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="hash_format"),
        CheckConstraint(
            "synthetic_identity_reference ~ '^SYN-ID-[A-Z0-9][A-Z0-9-]{0,42}$'",
            name="identity_synthetic",
        ),
        CheckConstraint(
            "(encrypted_content IS NULL) = (purged_at IS NOT NULL)", name="purge_consistent"
        ),
        Index(
            "ix_kyc_documents_application_type_version",
            "application_id",
            "document_type",
            "version",
        ),
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_applications.id", ondelete="RESTRICT")
    )
    document_type: Mapped[str] = mapped_column(String(24))
    version: Mapped[int] = mapped_column(Integer)
    synthetic_identity_reference: Mapped[str] = mapped_column(String(50))
    expires_on: Mapped[date] = mapped_column(Date)
    format: Mapped[str] = mapped_column(String(4))
    media_type: Mapped[str] = mapped_column(String(32))
    download_name: Mapped[str] = mapped_column(String(64), unique=True)
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    encrypted_content: Mapped[bytes | None] = mapped_column(LargeBinary)
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class KycVerification(UUIDPrimaryKey, CreatedTimestamp, Base):
    __tablename__ = "kyc_verifications"
    __table_args__ = (
        UniqueConstraint("actor_id", "application_id", "idempotency_key"),
        UniqueConstraint("application_id", "started_revision"),
        CheckConstraint("started_revision >= 1", name="started_revision_positive"),
        CheckConstraint("char_length(idempotency_key) BETWEEN 1 AND 128", name="key_bounds"),
        CheckConstraint("request_hash ~ '^[0-9a-f]{64}$'", name="hash_format"),
        CheckConstraint("evidence_version >= 0", name="evidence_nonnegative"),
        CheckConstraint(f"status IN ({KYC_STATES_SQL})", name="status_allowed"),
        CheckConstraint("attempt_count BETWEEN 0 AND 3", name="attempts_bounds"),
        CheckConstraint(
            "http_status IS NULL OR http_status IN (200,503)", name="http_status_allowed"
        ),
        CheckConstraint(
            "response_version IS NULL OR response_version >= 1", name="response_version_positive"
        ),
        CheckConstraint("jsonb_typeof(document_snapshot) = 'array'", name="documents_array"),
        CheckConstraint("jsonb_typeof(reason_codes) = 'array'", name="reasons_array"),
        CheckConstraint(
            "response_json IS NULL OR jsonb_typeof(response_json) = 'object'",
            name="response_object",
        ),
        CheckConstraint(
            "(completed_at IS NULL AND status = 'PENDING' AND http_status IS NULL "
            "AND response_json IS NULL AND response_version IS NULL) OR "
            "(completed_at IS NOT NULL AND status <> 'PENDING' AND http_status IS NOT NULL "
            "AND response_json IS NOT NULL AND response_version IS NOT NULL)",
            name="completion_consistent",
        ),
        Index("ix_kyc_verifications_application_created", "application_id", "created_at", "id"),
        Index("ix_kyc_verifications_application_evidence", "application_id", "evidence_version"),
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_applications.id", ondelete="RESTRICT")
    )
    actor_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    idempotency_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    started_revision: Mapped[int] = mapped_column(Integer)
    claim_token: Mapped[UUID] = mapped_column(Uuid(as_uuid=True))
    lease_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    evidence_version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(24))
    document_snapshot: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    reason_codes: Mapped[list[str]] = mapped_column(JSONB, default=list)
    provider_reference: Mapped[str | None] = mapped_column(String(100))
    provider_version: Mapped[str | None] = mapped_column(String(50))
    correlation_id: Mapped[str] = mapped_column(String(64))
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    http_status: Mapped[int | None] = mapped_column(Integer)
    response_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    response_version: Mapped[int | None] = mapped_column(Integer)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class KycProviderAttempt(UUIDPrimaryKey, CreatedTimestamp, Base):
    __tablename__ = "kyc_provider_attempts"
    __table_args__ = (
        UniqueConstraint("verification_id", "attempt_number"),
        CheckConstraint("attempt_number BETWEEN 1 AND 3", name="number_bounds"),
        CheckConstraint("duration_ms >= 0", name="duration_nonnegative"),
        CheckConstraint(
            "http_status IS NULL OR http_status BETWEEN 100 AND 599", name="http_status_bounds"
        ),
    )
    verification_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("kyc_verifications.id", ondelete="RESTRICT")
    )
    attempt_number: Mapped[int] = mapped_column(Integer)
    outcome: Mapped[str] = mapped_column(String(24))
    code: Mapped[str] = mapped_column(String(64))
    http_status: Mapped[int | None] = mapped_column(Integer)
    duration_ms: Mapped[int] = mapped_column(Integer)
    correlation_id: Mapped[str] = mapped_column(String(64))


class SyntheticIdentityClaim(CreatedTimestamp, Base):
    __tablename__ = "synthetic_identity_claims"
    __table_args__ = (
        CheckConstraint(
            "identity_reference ~ '^SYN-ID-[A-Z0-9][A-Z0-9-]{0,42}$'", name="identity_synthetic"
        ),
    )
    identity_reference: Mapped[str] = mapped_column(String(50), primary_key=True)
    owner_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    first_application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_applications.id", ondelete="RESTRICT")
    )


class MockProviderControl(Base):
    """Only isolated DB owners can select fixtures; development runtime has no grant."""

    __tablename__ = "mock_provider_controls"
    __table_args__ = (
        CheckConstraint(
            "provider_kind IN ('IDENTITY','CREDIT','INCOME','FRAUD','NOTIFICATION')",
            name="kind_allowed",
        ),
        CheckConstraint("char_length(scenario) BETWEEN 1 AND 50", name="scenario_nonblank"),
        CheckConstraint("facts IS NULL OR jsonb_typeof(facts) = 'object'", name="facts_object"),
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("loan_applications.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    provider_kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    scenario: Mapped[str] = mapped_column(String(50))
    facts: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
