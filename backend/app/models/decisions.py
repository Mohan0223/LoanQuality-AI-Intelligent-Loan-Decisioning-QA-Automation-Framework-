"""Versioned policies, fenced executions and immutable synthetic decision evidence."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.common import CreatedTimestamp, UUIDPrimaryKey


class DecisionPolicy(UUIDPrimaryKey, CreatedTimestamp, Base):
    __tablename__ = "decision_policies"
    __table_args__ = (
        UniqueConstraint("code", "version", name="uq_decision_policies_code_version"),
        UniqueConstraint("code", "effective_from", name="uq_decision_policies_code_effective"),
        UniqueConstraint("author_id", "idempotency_key", name="uq_decision_policies_author_key"),
        CheckConstraint(
            "(author_id IS NULL)=(idempotency_key IS NULL)", name="publication_key_consistent"
        ),
        CheckConstraint("code='DEMO-POLICY'", name="code_allowed"),
        CheckConstraint("version BETWEEN 1 AND 1000000", name="version_bounds"),
        CheckConstraint("checksum ~ '^[0-9a-f]{64}$'", name="checksum_format"),
        CheckConstraint("jsonb_typeof(definition)='object'", name="definition_object"),
    )
    code: Mapped[str] = mapped_column(String(32))
    version: Mapped[int] = mapped_column(Integer)
    checksum: Mapped[str] = mapped_column(String(64))
    definition: Mapped[dict[str, Any]] = mapped_column(JSONB)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    author_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128))


class DecisionExecution(UUIDPrimaryKey, CreatedTimestamp, Base):
    __tablename__ = "decision_executions"
    __table_args__ = (
        UniqueConstraint("actor_id", "application_id", "idempotency_key"),
        CheckConstraint("status IN ('RUNNING','COMPLETED','FAILED')", name="status_allowed"),
        CheckConstraint("request_hash ~ '^[0-9a-f]{64}$'", name="hash_format"),
        CheckConstraint(
            "http_status IS NULL OR http_status IN (200,503)", name="http_status_allowed"
        ),
        CheckConstraint("(completed_at IS NULL)=(status='RUNNING')", name="completion_consistent"),
        CheckConstraint(
            "jsonb_typeof(input_snapshot)='object' AND jsonb_typeof(evidence)='object'",
            name="snapshots_objects",
        ),
        Index(
            "ix_decision_executions_one_running",
            "application_id",
            unique=True,
            postgresql_where=text("status='RUNNING'"),
        ),
        Index("ix_decision_executions_application_created", "application_id", "created_at", "id"),
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_applications.id", ondelete="RESTRICT")
    )
    actor_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("decision_policies.id", ondelete="RESTRICT")
    )
    idempotency_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16))
    claim_token: Mapped[UUID] = mapped_column(Uuid(as_uuid=True))
    lease_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    input_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    evidence: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    correlation_id: Mapped[str] = mapped_column(String(64))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    response_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    response_version: Mapped[int | None] = mapped_column(Integer)
    http_status: Mapped[int | None] = mapped_column(Integer)


class LoanDecision(UUIDPrimaryKey, CreatedTimestamp, Base):
    __tablename__ = "loan_decisions"
    __table_args__ = (
        UniqueConstraint("execution_id"),
        UniqueConstraint("application_id"),
        CheckConstraint(
            "outcome IN ('APPROVED','REJECTED','MANUAL_REVIEW')", name="outcome_allowed"
        ),
        CheckConstraint("jsonb_typeof(snapshot)='object'", name="snapshot_object"),
    )
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_applications.id", ondelete="RESTRICT")
    )
    execution_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("decision_executions.id", ondelete="RESTRICT")
    )
    policy_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("decision_policies.id", ondelete="RESTRICT")
    )
    outcome: Mapped[str] = mapped_column(String(20))
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)


class DecisionAssignment(CreatedTimestamp, Base):
    __tablename__ = "decision_assignments"
    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("loan_applications.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    evaluator_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )


class DecisionProviderAttempt(UUIDPrimaryKey, CreatedTimestamp, Base):
    __tablename__ = "decision_provider_attempts"
    __table_args__ = (
        UniqueConstraint("execution_id", "provider_kind", "attempt_number"),
        CheckConstraint("provider_kind IN ('CREDIT','INCOME','FRAUD')", name="kind_allowed"),
        CheckConstraint("attempt_number BETWEEN 1 AND 3", name="attempt_bounds"),
        CheckConstraint("duration_ms >= 0", name="duration_nonnegative"),
    )
    execution_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("decision_executions.id", ondelete="RESTRICT")
    )
    provider_kind: Mapped[str] = mapped_column(String(16))
    attempt_number: Mapped[int] = mapped_column(Integer)
    outcome: Mapped[str] = mapped_column(String(32))
    code: Mapped[str] = mapped_column(String(64))
    http_status: Mapped[int | None] = mapped_column(Integer)
    duration_ms: Mapped[int] = mapped_column(Integer)
    correlation_id: Mapped[str] = mapped_column(String(64))
