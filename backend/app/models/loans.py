"""Initial applicant/product/application persistence, without decisioning behavior."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    column,
    func,
    literal_column,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.common import (
    APPLICATION_STATES_SQL,
    CreatedTimestamp,
    UpdatedTimestamp,
    UUIDPrimaryKey,
)


class Applicant(UUIDPrimaryKey, UpdatedTimestamp, Base):
    """An account's synthetic applicant profile; drafts may omit personal fields."""

    __tablename__ = "applicants"
    __table_args__ = (
        CheckConstraint("char_length(btrim(synthetic_reference)) > 0", name="reference_nonblank"),
        CheckConstraint("row_version >= 1", name="row_version_positive"),
        CheckConstraint(
            "employment_type IS NULL OR employment_type IN "
            "('SALARIED', 'SELF_EMPLOYED', 'STUDENT', 'UNEMPLOYED', 'RETIRED')",
            name="employment_type_allowed",
        ),
        CheckConstraint(
            "employment_months IS NULL OR employment_months >= 0",
            name="employment_months_nonnegative",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), unique=True
    )
    synthetic_reference: Mapped[str] = mapped_column(String(100), unique=True)
    row_version: Mapped[int] = mapped_column(Integer, default=1, server_default=text("1"))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    employment_type: Mapped[str | None] = mapped_column(String(20))
    employment_months: Mapped[int | None] = mapped_column(Integer)
    synthetic_phone: Mapped[str | None] = mapped_column(String(20))
    synthetic_address_reference: Mapped[str | None] = mapped_column(String(100))


class LoanProduct(UUIDPrimaryKey, UpdatedTimestamp, Base):
    """A version row; migration triggers later protect published business payloads."""

    __tablename__ = "loan_products"
    __table_args__ = (
        UniqueConstraint("code", "version"),
        CheckConstraint("char_length(btrim(code)) > 0", name="code_nonblank"),
        CheckConstraint("char_length(btrim(name)) > 0", name="name_nonblank"),
        CheckConstraint("char_length(btrim(description)) > 0", name="description_nonblank"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("status IN ('DRAFT', 'PUBLISHED', 'ARCHIVED')", name="status_allowed"),
        CheckConstraint(
            "minimum_amount >= 10000 AND maximum_amount <= 5000000 "
            "AND minimum_amount <= maximum_amount",
            name="amount_bounds",
        ),
        CheckConstraint(
            "minimum_tenure_months >= 6 AND maximum_tenure_months <= 360 "
            "AND minimum_tenure_months <= maximum_tenure_months",
            name="tenure_bounds",
        ),
        CheckConstraint("annual_interest_rate BETWEEN 0 AND 100", name="interest_rate_bounds"),
        CheckConstraint("minimum_credit_score BETWEEN 300 AND 900", name="credit_score_bounds"),
        CheckConstraint("jsonb_typeof(required_document_types) = 'array'", name="documents_array"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from", name="effective_interval"
        ),
        CheckConstraint("status <> 'ARCHIVED' OR effective_to IS NOT NULL", name="archive_closed"),
        ExcludeConstraint(
            ("code", "="),
            (
                func.tstzrange(
                    column("effective_from"), column("effective_to"), literal_column("'[)'")
                ),
                "&&",
            ),
            where=text("status IN ('PUBLISHED', 'ARCHIVED')"),
            using="gist",
            name="ex_loan_products_published_period",
        ),
        Index("ix_loan_products_status_effective", "status", "effective_from"),
    )

    code: Mapped[str] = mapped_column(String(50))
    version: Mapped[int] = mapped_column(Integer, default=1, server_default=text("1"))
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="DRAFT", server_default=text("'DRAFT'"))
    minimum_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    maximum_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    minimum_tenure_months: Mapped[int] = mapped_column(Integer)
    maximum_tenure_months: Mapped[int] = mapped_column(Integer)
    annual_interest_rate: Mapped[Decimal] = mapped_column(Numeric(8, 4))
    minimum_credit_score: Mapped[int] = mapped_column(Integer)
    required_document_types: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    effective_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LoanApplication(UUIDPrimaryKey, UpdatedTimestamp, Base):
    """An owned draft or submitted application pinned to one product-version row."""

    __tablename__ = "loan_applications"
    __table_args__ = (
        CheckConstraint("char_length(btrim(application_number)) > 0", name="number_nonblank"),
        CheckConstraint(f"status IN ({APPLICATION_STATES_SQL})", name="status_allowed"),
        CheckConstraint("row_version >= 1", name="row_version_positive"),
        CheckConstraint(
            "requested_amount IS NULL OR requested_amount BETWEEN 10000 AND 5000000",
            name="amount_bounds",
        ),
        CheckConstraint(
            "tenure_months IS NULL OR tenure_months BETWEEN 6 AND 360", name="tenure_bounds"
        ),
        CheckConstraint(
            "submission_snapshot IS NULL OR jsonb_typeof(submission_snapshot) = 'object'",
            name="snapshot_object",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'WITHDRAWN') OR "
            "(submitted_at IS NOT NULL AND accepted_terms_at IS NOT NULL "
            "AND loan_product_id IS NOT NULL AND requested_amount IS NOT NULL "
            "AND tenure_months IS NOT NULL AND submission_snapshot IS NOT NULL)",
            name="submission_complete",
        ),
        Index("ix_loan_applications_owner_created", "applicant_id", "created_at", "id"),
        Index("ix_loan_applications_status_created", "status", "created_at", "id"),
    )

    applicant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("applicants.id", ondelete="RESTRICT")
    )
    loan_product_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_products.id", ondelete="RESTRICT"), index=True
    )
    application_number: Mapped[str] = mapped_column(String(50), unique=True)
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", server_default=text("'DRAFT'"))
    row_version: Mapped[int] = mapped_column(Integer, default=1, server_default=text("1"))
    requested_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    tenure_months: Mapped[int | None] = mapped_column(Integer)
    purpose: Mapped[str | None] = mapped_column(String(255))
    synthetic_kyc_reference: Mapped[str | None] = mapped_column(String(100))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_terms_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submission_snapshot: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))


class FinancialProfile(UUIDPrimaryKey, UpdatedTimestamp, Base):
    """Application-specific declared values; API precision checks arrive with forms."""

    __tablename__ = "financial_profiles"
    __table_args__ = (
        CheckConstraint(
            "monthly_income IS NULL OR (monthly_income >= 0 AND monthly_income <> 'NaN'::numeric)",
            name="income_nonnegative",
        ),
        CheckConstraint(
            "existing_monthly_debt IS NULL OR "
            "(existing_monthly_debt >= 0 AND existing_monthly_debt <> 'NaN'::numeric)",
            name="debt_nonnegative",
        ),
        CheckConstraint(
            "monthly_expenses IS NULL OR "
            "(monthly_expenses >= 0 AND monthly_expenses <> 'NaN'::numeric)",
            name="expenses_nonnegative",
        ),
        CheckConstraint(
            "declared_credit_score IS NULL OR declared_credit_score BETWEEN 300 AND 900",
            name="declared_score_bounds",
        ),
    )

    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_applications.id", ondelete="RESTRICT"), unique=True
    )
    monthly_income: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    existing_monthly_debt: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    monthly_expenses: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    declared_credit_score: Mapped[int | None] = mapped_column(Integer)


class ApplicationStatusHistory(UUIDPrimaryKey, Base):
    """Appendable transition facts; authorization/state-machine behavior comes later."""

    __tablename__ = "application_status_history"
    __table_args__ = (
        CheckConstraint(
            f"from_status IS NULL OR from_status IN ({APPLICATION_STATES_SQL})",
            name="from_status_allowed",
        ),
        CheckConstraint(f"to_status IN ({APPLICATION_STATES_SQL})", name="to_status_allowed"),
        CheckConstraint("from_status IS NULL OR from_status <> to_status", name="state_changes"),
        CheckConstraint("char_length(btrim(reason_code)) > 0", name="reason_nonblank"),
        CheckConstraint("char_length(btrim(request_id)) > 0", name="request_nonblank"),
        Index("ix_application_history_timeline", "application_id", "occurred_at", "id"),
    )

    application_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_applications.id", ondelete="RESTRICT")
    )
    from_status: Mapped[str | None] = mapped_column(String(30))
    to_status: Mapped[str] = mapped_column(String(30))
    actor_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    reason_code: Mapped[str] = mapped_column(String(100))
    reason_text: Mapped[str | None] = mapped_column(String(255))
    request_id: Mapped[str] = mapped_column(String(64))
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class IdempotencyRequest(UUIDPrimaryKey, CreatedTimestamp, Base):
    """Durable actor-scoped responses; keys never expire into duplicate loan effects."""

    __tablename__ = "idempotency_requests"
    __table_args__ = (
        UniqueConstraint("actor_id", "request_scope", "idempotency_key"),
        CheckConstraint("char_length(btrim(request_scope)) > 0", name="scope_nonblank"),
        CheckConstraint("char_length(btrim(idempotency_key)) > 0", name="key_nonblank"),
        CheckConstraint("request_hash ~ '^[0-9a-f]{64}$'", name="hash_format"),
        CheckConstraint("jsonb_typeof(response_json) = 'object'", name="response_object"),
        CheckConstraint("response_version >= 1", name="version_positive"),
        CheckConstraint("http_status IN (200, 201)", name="status_allowed"),
        Index("ix_idempotency_requests_resource", "resource_id"),
    )

    actor_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    request_scope: Mapped[str] = mapped_column(String(100))
    idempotency_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    resource_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("loan_applications.id", ondelete="RESTRICT")
    )
    response_json: Mapped[dict[str, object]] = mapped_column(JSONB)
    response_version: Mapped[int] = mapped_column(Integer)
    http_status: Mapped[int] = mapped_column(Integer)
