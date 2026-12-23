"""Redacted audit metadata; migration grants enforce append-only application access."""

from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.common import CreatedTimestamp, UUIDPrimaryKey


class AuditLog(UUIDPrimaryKey, CreatedTimestamp, Base):
    """Store explicit redacted event details rather than raw requests or credentials."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        CheckConstraint("char_length(btrim(event_name)) > 0", name="event_nonblank"),
        CheckConstraint("char_length(btrim(target_type)) > 0", name="target_type_nonblank"),
        CheckConstraint("char_length(btrim(request_id)) > 0", name="request_nonblank"),
        CheckConstraint("jsonb_typeof(details) = 'object'", name="details_object"),
        Index("ix_audit_logs_timeline", "created_at", "id"),
        Index("ix_audit_logs_target", "target_type", "target_id"),
        Index("ix_audit_logs_request", "request_id"),
    )

    actor_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    event_name: Mapped[str] = mapped_column(String(100))
    target_type: Mapped[str] = mapped_column(String(100))
    target_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    request_id: Mapped[str] = mapped_column(String(64))
    details: Mapped[dict[str, object]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
