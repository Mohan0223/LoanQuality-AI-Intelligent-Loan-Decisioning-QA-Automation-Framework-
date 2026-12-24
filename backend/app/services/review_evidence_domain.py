"""Pure evidence-request plans; adapters must authorize and reload under locks.

These contracts perform no I/O. A plan is not permission to persist, deliver mail,
upload documents, refresh KYC or resolve a review. Private event text is deliberately
absent: publishing requires a separately supplied applicant-facing instruction.
"""

from datetime import datetime, timedelta
from typing import Literal, Self
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from app.services.manual_review import ResolutionCommand, ReviewConflict, ReviewModel

EvidenceDocumentType = Literal[
    "SYNTHETIC_IDENTITY", "MOCK_PAN", "ADDRESS_PROOF", "INCOME_PROOF", "EMPLOYMENT_PROOF"
]
EvidenceRequestStatus = Literal["OPEN", "EXPIRED", "CANCELLED", "CLOSED"]


class PublishEvidenceCommand(ReviewModel):
    application_id: UUID
    source_event_id: UUID
    expected_version: int = Field(ge=1)
    public_instruction: str = Field(min_length=10, max_length=1000, repr=False)
    valid_for_hours: int = Field(default=72, ge=1, le=168)

    @field_validator("public_instruction")
    @classmethod
    def valid_instruction(cls, value: str) -> str:
        return ResolutionCommand.valid_reason(value)


class CancelEvidenceCommand(ReviewModel):
    application_id: UUID
    request_id: UUID
    expected_version: int = Field(ge=1)


class EvidenceReviewContext(ReviewModel):
    """Server-loaded live authority and application facts, never request-body facts."""

    application_id: UUID
    applicant_user_id: UUID
    reviewer_id: UUID
    assigned_reviewer_id: UUID | None
    reviewer_roles: frozenset[str]
    reviewer_active: bool
    reviewer_verified: bool
    can_read_assigned: bool
    can_comment_assigned: bool
    application_status: str
    row_version: int = Field(ge=1)
    prior_decision_id: UUID
    prior_outcome: str
    policy_id: UUID
    already_resolved: bool


class EvidencePublishContext(EvidenceReviewContext):
    source_event_id: UUID
    source_application_id: UUID
    source_prior_decision_id: UUID
    source_policy_id: UUID
    source_kind: str
    source_document_type: EvidenceDocumentType | None
    source_already_published: bool


class EvidencePublicationPlan(ReviewModel):
    application_id: UUID
    source_event_id: UUID
    publisher_id: UUID
    document_type: EvidenceDocumentType
    public_instruction: str = Field(repr=False)
    previous_version: int
    next_version: int
    created_at: datetime
    expires_at: datetime


class EvidenceRequestSnapshot(ReviewModel):
    """Validated stored facts; internal event notes are not part of this record."""

    id: UUID
    application_id: UUID
    source_event_id: UUID
    publisher_id: UUID
    document_type: EvidenceDocumentType
    public_instruction: str = Field(min_length=10, max_length=1000, repr=False)
    created_at: datetime
    expires_at: datetime
    cancelled_at: datetime | None = None
    cancelled_by: UUID | None = None

    @field_validator("public_instruction")
    @classmethod
    def valid_instruction(cls, value: str) -> str:
        return ResolutionCommand.valid_reason(value)

    @model_validator(mode="after")
    def valid_lifecycle(self) -> Self:
        _aware(self.created_at)
        _aware(self.expires_at)
        interval = self.expires_at - self.created_at
        if not timedelta(hours=1) <= interval <= timedelta(hours=168):
            raise ValueError("Evidence requests must last between one and 168 hours.")
        if (self.cancelled_at is None) != (self.cancelled_by is None):
            raise ValueError("Cancellation requires both actor and timestamp.")
        if self.cancelled_at is not None:
            _aware(self.cancelled_at)
            if self.cancelled_at < self.created_at:
                raise ValueError("Cancellation cannot precede publication.")
        return self


class EvidenceCancellationPlan(ReviewModel):
    application_id: UUID
    request_id: UUID
    cancelled_by: UUID
    cancelled_at: datetime
    previous_version: int
    next_version: int
    changed: bool


class PublicEvidenceRequest(ReviewModel):
    """Explicit public allowlist; adapters still owe applicant ownership checks."""

    id: UUID
    document_type: EvidenceDocumentType
    public_instruction: str = Field(repr=False)
    status: EvidenceRequestStatus
    created_at: datetime
    expires_at: datetime
    cancelled_at: datetime | None


def _aware(value: datetime) -> None:
    if value.utcoffset() is None:
        raise ValueError("Evidence-request timestamps must include time zones.")


def _guard(context: EvidenceReviewContext, *, application_id: UUID, expected_version: int) -> None:
    if (
        not context.reviewer_active
        or not context.reviewer_verified
        or not context.can_read_assigned
        or not context.can_comment_assigned
        or not context.reviewer_roles.intersection({"LOAN_OFFICER", "RISK_ANALYST"})
        or context.assigned_reviewer_id != context.reviewer_id
        or context.applicant_user_id == context.reviewer_id
    ):
        raise ReviewConflict("review_forbidden")
    if (
        application_id != context.application_id
        or expected_version != context.row_version
        or context.application_status != "MANUAL_REVIEW"
        or context.prior_outcome != "MANUAL_REVIEW"
        or context.already_resolved
    ):
        raise ReviewConflict("review_state_conflict")


def prepare_evidence_publication(
    command: PublishEvidenceCommand, context: EvidencePublishContext, *, now: datetime
) -> EvidencePublicationPlan:
    """Derive category from an unpublished, immutable event of this assessment.

    No override grant is required for requesting evidence. This does not authorize
    approval, and no KYC/decision state is accepted or changed by this function.
    """
    _aware(now)
    _guard(
        context, application_id=command.application_id, expected_version=command.expected_version
    )
    if (
        command.source_event_id != context.source_event_id
        or context.source_application_id != context.application_id
        or context.source_prior_decision_id != context.prior_decision_id
        or context.source_policy_id != context.policy_id
        or context.source_kind != "EVIDENCE_REQUEST"
        or context.source_document_type is None
        or context.source_already_published
    ):
        raise ReviewConflict("evidence_request_conflict")
    return EvidencePublicationPlan(
        application_id=context.application_id,
        source_event_id=context.source_event_id,
        publisher_id=context.reviewer_id,
        document_type=context.source_document_type,
        public_instruction=command.public_instruction,
        previous_version=context.row_version,
        next_version=context.row_version + 1,
        created_at=now,
        expires_at=now + timedelta(hours=command.valid_for_hours),
    )


def evidence_request_status(
    request: EvidenceRequestSnapshot, *, application_status: str, now: datetime
) -> EvidenceRequestStatus:
    """Cancellation wins; closed application wins over expiry; expiry is exclusive."""
    _aware(now)
    if now < request.created_at:
        raise ValueError("Current time cannot precede publication.")
    if request.cancelled_at is not None:
        if now < request.cancelled_at:
            raise ValueError("Current time cannot precede recorded cancellation.")
        return "CANCELLED"
    if application_status != "MANUAL_REVIEW":
        return "CLOSED"
    return "EXPIRED" if now >= request.expires_at else "OPEN"


def prepare_evidence_cancellation(
    command: CancelEvidenceCommand,
    context: EvidenceReviewContext,
    request: EvidenceRequestSnapshot,
    *,
    now: datetime,
) -> EvidenceCancellationPlan:
    _aware(now)
    _guard(
        context, application_id=command.application_id, expected_version=command.expected_version
    )
    if request.id != command.request_id or request.application_id != context.application_id:
        raise ReviewConflict("evidence_request_conflict")
    status = evidence_request_status(
        request, application_status=context.application_status, now=now
    )
    if status == "EXPIRED":
        raise ReviewConflict("evidence_request_conflict")
    changed = status != "CANCELLED"
    cancelled_by, cancelled_at = context.reviewer_id, now
    if request.cancelled_by is not None and request.cancelled_at is not None:
        cancelled_by, cancelled_at = request.cancelled_by, request.cancelled_at
    return EvidenceCancellationPlan(
        application_id=context.application_id,
        request_id=request.id,
        cancelled_by=cancelled_by,
        cancelled_at=cancelled_at,
        previous_version=context.row_version,
        next_version=context.row_version + int(changed),
        changed=changed,
    )


def public_evidence_request(
    request: EvidenceRequestSnapshot, *, application_status: str, now: datetime
) -> PublicEvidenceRequest:
    return PublicEvidenceRequest(
        id=request.id,
        document_type=request.document_type,
        public_instruction=request.public_instruction,
        status=evidence_request_status(request, application_status=application_status, now=now),
        created_at=request.created_at,
        expires_at=request.expires_at,
        cancelled_at=request.cancelled_at,
    )
