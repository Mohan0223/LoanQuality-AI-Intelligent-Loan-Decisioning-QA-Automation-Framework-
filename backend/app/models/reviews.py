"""Scoped review authority and append-only resolutions of automatic review outcomes."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.common import CreatedTimestamp, UUIDPrimaryKey


class ReviewAssignment(CreatedTimestamp, Base):
    __tablename__ = "review_assignments"
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("loan_applications.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    reviewer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    assigned_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )


class ReviewOverrideGrant(UUIDPrimaryKey, CreatedTimestamp, Base):
    __tablename__ = "review_override_grants"
    __table_args__ = (
        CheckConstraint("expires_at > starts_at", name="positive_interval"),
        CheckConstraint("reviewer_id <> granted_by", name="no_self_grant"),
        CheckConstraint("revoked_at IS NULL OR revoked_at >= starts_at", name="revocation_time"),
        Index("ix_review_grants_scope", "application_id", "reviewer_id", "created_at", "id"),
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_applications.id", ondelete="RESTRICT")
    )
    reviewer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    granted_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReviewResolution(UUIDPrimaryKey, CreatedTimestamp, Base):
    __tablename__ = "review_resolutions"
    __table_args__ = (
        CheckConstraint("outcome IN ('APPROVED','REJECTED')", name="outcome_allowed"),
        CheckConstraint(
            "(outcome='APPROVED' AND public_reason_code='MANUAL_APPROVAL') OR "
            "(outcome='REJECTED' AND public_reason_code='MANUAL_REJECTION')",
            name="public_reason_matches",
        ),
        CheckConstraint(
            "internal_reason=btrim(internal_reason) AND "
            "char_length(internal_reason) BETWEEN 10 AND 1000",
            name="reason_bounds",
        ),
        CheckConstraint(
            "previous_version >= 1 AND next_version=previous_version+1", name="revision"
        ),
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_applications.id", ondelete="RESTRICT"), unique=True
    )
    prior_decision_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_decisions.id", ondelete="RESTRICT"), unique=True
    )
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("decision_policies.id", ondelete="RESTRICT")
    )
    reviewer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    grant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("review_override_grants.id", ondelete="RESTRICT")
    )
    outcome: Mapped[str] = mapped_column(String(20))
    public_reason_code: Mapped[str] = mapped_column(String(32))
    internal_reason: Mapped[str] = mapped_column(String(1000))
    previous_version: Mapped[int] = mapped_column(Integer)
    next_version: Mapped[int] = mapped_column(Integer)
    resolved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ReviewEvent(UUIDPrimaryKey, CreatedTimestamp, Base):
    __tablename__ = "review_events"
    __table_args__ = (
        UniqueConstraint("application_id", "next_version"),
        UniqueConstraint(
            "id",
            "application_id",
            "requested_document_type",
            name="uq_review_events_evidence_source",
        ),
        CheckConstraint(
            "kind IN ('COMMENT','EVIDENCE_REQUEST','RECOMMENDATION')", name="kind_allowed"
        ),
        CheckConstraint(
            "internal_text=btrim(internal_text) AND char_length(internal_text) BETWEEN 1 AND 2000 "
            "AND internal_text !~ '[[:cntrl:]]'",
            name="text_bounds",
        ),
        CheckConstraint(
            "previous_version >= 1 AND next_version=previous_version+1", name="revision"
        ),
        CheckConstraint(
            "(kind='COMMENT' AND recommended_outcome IS NULL AND requested_document_type "
            "IS NULL) OR "
            "(kind='RECOMMENDATION' AND recommended_outcome IS NOT NULL "
            "AND recommended_outcome IN ('APPROVED','REJECTED') AND "
            "requested_document_type IS NULL "
            "AND char_length(internal_text)>=10) OR "
            "(kind='EVIDENCE_REQUEST' AND recommended_outcome IS NULL "
            "AND requested_document_type IS NOT NULL AND requested_document_type IN "
            "('SYNTHETIC_IDENTITY','MOCK_PAN','ADDRESS_PROOF','INCOME_PROOF','EMPLOYMENT_PROOF') "
            "AND char_length(internal_text)>=10)",
            name="kind_payload",
        ),
        Index("ix_review_events_timeline", "application_id", "next_version", "id"),
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_applications.id", ondelete="RESTRICT")
    )
    actor_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    prior_decision_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_decisions.id", ondelete="RESTRICT")
    )
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("decision_policies.id", ondelete="RESTRICT")
    )
    kind: Mapped[str] = mapped_column(String(24))
    internal_text: Mapped[str] = mapped_column(String(2000))
    recommended_outcome: Mapped[str | None] = mapped_column(String(20))
    requested_document_type: Mapped[str | None] = mapped_column(String(24))
    previous_version: Mapped[int] = mapped_column(Integer)
    next_version: Mapped[int] = mapped_column(Integer)


class ReviewEvidenceRequest(UUIDPrimaryKey, CreatedTimestamp, Base):
    __tablename__ = "review_evidence_requests"
    __table_args__ = (
        ForeignKeyConstraint(
            ["source_event_id", "application_id", "document_type"],
            [
                "review_events.id",
                "review_events.application_id",
                "review_events.requested_document_type",
            ],
            name="fk_review_evidence_requests_source",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "public_instruction=btrim(public_instruction) AND "
            "char_length(public_instruction) BETWEEN 10 AND 1000 AND "
            "public_instruction !~ '[[:cntrl:]]'",
            name="instruction_bounds",
        ),
        CheckConstraint(
            "expires_at >= created_at + interval '1 hour' AND "
            "expires_at <= created_at + interval '168 hours'",
            name="validity_bounds",
        ),
        CheckConstraint(
            "(cancelled_at IS NULL AND cancelled_by IS NULL) OR "
            "(cancelled_at IS NOT NULL AND cancelled_by IS NOT NULL AND cancelled_at>=created_at)",
            name="cancellation_shape",
        ),
        Index("ix_review_evidence_requests_timeline", "application_id", "created_at", "id"),
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_applications.id", ondelete="RESTRICT")
    )
    source_event_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), unique=True)
    publisher_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    document_type: Mapped[str] = mapped_column(String(24))
    public_instruction: Mapped[str] = mapped_column(String(1000))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )


class ReviewEvidenceSubmission(UUIDPrimaryKey, CreatedTimestamp, Base):
    __tablename__ = "review_evidence_submissions"
    __table_args__ = (
        UniqueConstraint("request_id"),
        CheckConstraint("size_bytes BETWEEN 1 AND 10485760", name="size_bounds"),
        CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="hash_format"),
        CheckConstraint("format IN ('pdf','png','jpeg')", name="format_allowed"),
        CheckConstraint(
            "document_type IN ('SYNTHETIC_IDENTITY','MOCK_PAN','ADDRESS_PROOF',"
            "'INCOME_PROOF','EMPLOYMENT_PROOF')",
            name="type_allowed",
        ),
        CheckConstraint(
            "previous_version >= 1 AND next_version=previous_version+1", name="revision"
        ),
        Index("ix_review_evidence_submissions_application", "application_id", "created_at", "id"),
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_applications.id", ondelete="RESTRICT")
    )
    request_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("review_evidence_requests.id", ondelete="RESTRICT")
    )
    submitted_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    prior_decision_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_decisions.id", ondelete="RESTRICT")
    )
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("decision_policies.id", ondelete="RESTRICT")
    )
    assessed_kyc_revision: Mapped[int] = mapped_column(Integer)
    document_type: Mapped[str] = mapped_column(String(24))
    subject_reference: Mapped[str] = mapped_column(String(50))
    sha256: Mapped[str] = mapped_column(String(64))
    format: Mapped[str] = mapped_column(String(4))
    media_type: Mapped[str] = mapped_column(String(32))
    size_bytes: Mapped[int] = mapped_column(Integer)
    download_name: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    encrypted_content: Mapped[bytes | None] = mapped_column(LargeBinary)
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    previous_version: Mapped[int] = mapped_column(Integer)
    next_version: Mapped[int] = mapped_column(Integer)


class ReviewEvidenceVerification(UUIDPrimaryKey, CreatedTimestamp, Base):
    __tablename__ = "review_evidence_verifications"
    __table_args__ = (
        UniqueConstraint("submission_id", "claim_token"),
        CheckConstraint(
            "status IN ('PENDING','VERIFIED','REJECTED','SERVICE_UNAVAILABLE','EXPIRED')",
            name="status_allowed",
        ),
        CheckConstraint(
            "started_revision >= 1 AND completed_revision IS NULL OR "
            "completed_revision=started_revision+1",
            name="revision",
        ),
        CheckConstraint("lease_expires_at > started_at", name="lease_positive"),
        Index("ix_review_evidence_verifications_submission", "submission_id", "created_at", "id"),
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_applications.id", ondelete="RESTRICT")
    )
    request_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("review_evidence_requests.id", ondelete="RESTRICT")
    )
    submission_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("review_evidence_submissions.id", ondelete="RESTRICT")
    )
    started_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    claim_token: Mapped[UUID] = mapped_column(Uuid(as_uuid=True))
    started_revision: Mapped[int] = mapped_column(Integer)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    lease_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(24))
    outcome_code: Mapped[str | None] = mapped_column(String(64))
    content_sha256: Mapped[str] = mapped_column(String(64))
    provider_reference: Mapped[str | None] = mapped_column(String(100))
    completed_revision: Mapped[int | None] = mapped_column(Integer)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReviewEvidenceAcceptance(UUIDPrimaryKey, CreatedTimestamp, Base):
    __tablename__ = "review_evidence_acceptances"
    __table_args__ = (
        UniqueConstraint("request_id"),
        UniqueConstraint("submission_id"),
        CheckConstraint(
            "previous_version >= 1 AND next_version=previous_version+1", name="revision"
        ),
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_applications.id", ondelete="RESTRICT")
    )
    request_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("review_evidence_requests.id", ondelete="RESTRICT")
    )
    submission_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("review_evidence_submissions.id", ondelete="RESTRICT")
    )
    verification_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("review_evidence_verifications.id", ondelete="RESTRICT")
    )
    accepted_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    prior_decision_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_decisions.id", ondelete="RESTRICT")
    )
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("decision_policies.id", ondelete="RESTRICT")
    )
    assessed_kyc_revision: Mapped[int] = mapped_column(Integer)
    internal_reason: Mapped[str] = mapped_column(String(1000))
    previous_version: Mapped[int] = mapped_column(Integer)
    next_version: Mapped[int] = mapped_column(Integer)
