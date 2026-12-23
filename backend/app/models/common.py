"""Reusable typed identity/timestamp columns and application state values."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

APPLICATION_STATES_SQL = (
    "'DRAFT', 'SUBMITTED', 'VALIDATING', 'KYC_PENDING', 'RISK_ASSESSMENT', "
    "'FRAUD_CHECK', 'DECISION_PENDING', 'MANUAL_REVIEW', 'APPROVED', 'REJECTED', "
    "'WITHDRAWN', 'PROCESSING_ERROR'"
)


class UUIDPrimaryKey:
    """Generate UUIDs in Python; direct SQL callers must provide their own IDs."""

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)


class CreatedTimestamp:
    """Record creation using the database's timezone-aware transaction clock."""

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UpdatedTimestamp(CreatedTimestamp):
    """Maintain an ORM update timestamp; raw SQL must set updated_at deliberately."""

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
