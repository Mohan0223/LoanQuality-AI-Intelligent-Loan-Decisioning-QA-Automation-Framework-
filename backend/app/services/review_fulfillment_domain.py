"""Pure supplemental upload/acceptance preflight, not a runtime authorization boundary.

Adapters must authenticate, lock/reload authoritative facts, validate the actual
synthetic template bytes and encrypt retained content. These plans do not mutate
KYC, replace assessed documents, run a provider or approve a loan. Verification
proofs describe completed, durably fenced operations, never caller-supplied claims.
"""

from datetime import UTC, datetime, timedelta
from typing import Literal, Self
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from app.services.manual_review import ResolutionCommand, ReviewConflict, ReviewModel
from app.services.review_evidence_domain import (
    EvidenceDocumentType,
    EvidenceRequestSnapshot,
    EvidenceReviewContext,
    evidence_request_status,
)

MAX_VERIFICATION_AGE = timedelta(hours=24)


def _aware(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise ValueError("Supplemental evidence times must include time zones.")
    return value.astimezone(UTC)


class FulfillmentCommand(ReviewModel):
    application_id: UUID
    request_id: UUID
    expected_version: int = Field(ge=1)


class AcceptEvidenceCommand(FulfillmentCommand):
    submission_id: UUID
    verification_id: UUID
    internal_reason: str = Field(min_length=10, max_length=1000, repr=False)

    @field_validator("internal_reason")
    @classmethod
    def valid_reason(cls, value: str) -> str:
        return ResolutionCommand.valid_reason(value)


class FulfillmentCase(ReviewModel):
    """Current case and immutable source-event bindings, loaded by the adapter."""

    application_id: UUID
    applicant_user_id: UUID
    application_status: str
    row_version: int = Field(ge=1)
    prior_decision_id: UUID
    prior_outcome: str
    policy_id: UUID
    assessed_kyc_revision: int = Field(ge=0)
    request_prior_decision_id: UUID
    request_policy_id: UUID
    expected_subject_reference: str = Field(pattern=r"^SYN-ID-[A-Z0-9][A-Z0-9-]{0,42}$", repr=False)
    already_resolved: bool


class EvidenceOwner(ReviewModel):
    user_id: UUID
    active: bool
    verified: bool
    roles: frozenset[str]
    permissions: frozenset[str]


class SupplementalDocument(ReviewModel):
    """Facts derived from successfully validated bytes, not an HTTP upload body."""

    document_type: EvidenceDocumentType
    subject_reference: str = Field(pattern=r"^SYN-ID-[A-Z0-9][A-Z0-9-]{0,42}$", repr=False)
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$", repr=False)
    size_bytes: int = Field(ge=1)
    format: Literal["pdf", "png", "jpeg"]
    valid_until: datetime

    @field_validator("valid_until")
    @classmethod
    def aware_expiry(cls, value: datetime) -> datetime:
        return _aware(value)


class SubmissionContext(ReviewModel):
    case: FulfillmentCase
    request: EvidenceRequestSnapshot
    owner: EvidenceOwner
    has_submission: bool
    remaining_document_slots: int = Field(ge=0)
    max_file_bytes: int = Field(ge=1, le=10 * 1024 * 1024)


class EvidenceSubmissionPlan(ReviewModel):
    application_id: UUID
    request_id: UUID
    prior_decision_id: UUID
    policy_id: UUID
    assessed_kyc_revision: int
    submitted_by: UUID
    document: SupplementalDocument
    submitted_at: datetime
    previous_version: int
    next_version: int


class SupplementalSubmission(ReviewModel):
    """One immutable document snapshot per request; replacement needs a new request."""

    id: UUID
    application_id: UUID
    request_id: UUID
    prior_decision_id: UUID
    policy_id: UUID
    assessed_kyc_revision: int = Field(ge=0)
    submitted_by: UUID
    document: SupplementalDocument
    submitted_at: datetime
    previous_version: int = Field(ge=1)
    next_version: int = Field(ge=2)

    @field_validator("submitted_at")
    @classmethod
    def aware_submission(cls, value: datetime) -> datetime:
        return _aware(value)

    @model_validator(mode="after")
    def valid_revision(self) -> Self:
        _aware(self.submitted_at)
        if self.next_version != self.previous_version + 1:
            raise ValueError("Submission must advance exactly one revision.")
        if self.document.valid_until <= self.submitted_at:
            raise ValueError("Submitted evidence must be unexpired.")
        return self


class SupplementalVerification(ReviewModel):
    """Completed server proof; fencing must also be enforced by transactional storage."""

    id: UUID
    claim_id: UUID
    application_id: UUID
    request_id: UUID
    submission_id: UUID
    prior_decision_id: UUID
    policy_id: UUID
    document_type: EvidenceDocumentType
    subject_reference: str = Field(pattern=r"^SYN-ID-[A-Z0-9][A-Z0-9-]{0,42}$", repr=False)
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$", repr=False)
    outcome: Literal["VERIFIED", "REJECTED", "SERVICE_UNAVAILABLE"]
    started_at: datetime
    lease_until: datetime
    completed_at: datetime
    valid_until: datetime | None
    claim_version: int = Field(ge=2)
    completed_version: int = Field(ge=3)

    @field_validator("started_at", "lease_until", "completed_at")
    @classmethod
    def aware_times(cls, value: datetime) -> datetime:
        return _aware(value)

    @field_validator("valid_until")
    @classmethod
    def aware_validity(cls, value: datetime | None) -> datetime | None:
        return _aware(value) if value is not None else None

    @model_validator(mode="after")
    def valid_completion(self) -> Self:
        _aware(self.started_at)
        _aware(self.lease_until)
        _aware(self.completed_at)
        if (
            not self.started_at < self.lease_until <= self.started_at + timedelta(minutes=5)
            or self.completed_at >= self.lease_until
        ):
            raise ValueError("Verification must finish before its bounded claim lease expires.")
        if self.completed_at < self.started_at or self.completed_version != self.claim_version + 1:
            raise ValueError("Use a completed, revision-fenced verification.")
        if self.outcome == "VERIFIED":
            if self.valid_until is None:
                raise ValueError("Verified evidence requires an expiry.")
            _aware(self.valid_until)
            if not self.completed_at < self.valid_until <= self.completed_at + MAX_VERIFICATION_AGE:
                raise ValueError("Verification validity must be positive and at most 24 hours.")
        elif self.valid_until is not None:
            raise ValueError("Unverified evidence cannot carry a verified-validity window.")
        return self


class AcceptanceContext(ReviewModel):
    case: FulfillmentCase
    request: EvidenceRequestSnapshot
    reviewer: EvidenceReviewContext
    submission: SupplementalSubmission
    verification: SupplementalVerification | None
    latest_claim_id: UUID | None
    content_available: bool
    already_accepted: bool


class EvidenceAcceptancePlan(ReviewModel):
    application_id: UUID
    request_id: UUID
    submission_id: UUID
    verification_id: UUID
    claim_id: UUID
    prior_decision_id: UUID
    policy_id: UUID
    assessed_kyc_revision: int
    accepted_by: UUID
    internal_reason: str = Field(repr=False)
    accepted_at: datetime
    previous_version: int
    next_version: int


def _case_guard(
    command: FulfillmentCommand,
    case: FulfillmentCase,
    request: EvidenceRequestSnapshot,
    now: datetime,
) -> None:
    _aware(now)
    if (
        command.application_id != case.application_id
        or command.expected_version != case.row_version
        or case.application_status != "MANUAL_REVIEW"
        or case.prior_outcome != "MANUAL_REVIEW"
        or case.already_resolved
    ):
        raise ReviewConflict("review_state_conflict")
    if (
        command.request_id != request.id
        or request.application_id != case.application_id
        or case.request_prior_decision_id != case.prior_decision_id
        or case.request_policy_id != case.policy_id
        or evidence_request_status(request, application_status=case.application_status, now=now)
        != "OPEN"
    ):
        raise ReviewConflict("evidence_request_conflict")


def _document_matches(
    document: SupplementalDocument,
    case: FulfillmentCase,
    request: EvidenceRequestSnapshot,
    now: datetime,
) -> bool:
    return (
        document.document_type == request.document_type
        and document.subject_reference == case.expected_subject_reference
        and document.valid_until > now
    )


def prepare_evidence_submission(
    command: FulfillmentCommand,
    context: SubmissionContext,
    document: SupplementalDocument,
    *,
    now: datetime,
) -> EvidenceSubmissionPlan:
    owner, case, request = context.owner, context.case, context.request
    if (
        not owner.active
        or not owner.verified
        or "APPLICANT" not in owner.roles
        or not {"loan:read_own", "kyc:manage_own"} <= owner.permissions
        or owner.user_id != case.applicant_user_id
    ):
        raise ReviewConflict("evidence_fulfillment_forbidden")
    now = _aware(now)
    _case_guard(command, case, request, now)
    if (
        context.has_submission
        or context.remaining_document_slots == 0
        or document.size_bytes > context.max_file_bytes
        or not _document_matches(document, case, request, now)
    ):
        raise ReviewConflict("evidence_submission_conflict")
    return EvidenceSubmissionPlan(
        application_id=case.application_id,
        request_id=request.id,
        prior_decision_id=case.prior_decision_id,
        policy_id=case.policy_id,
        assessed_kyc_revision=case.assessed_kyc_revision,
        submitted_by=owner.user_id,
        document=document,
        submitted_at=now,
        previous_version=case.row_version,
        next_version=case.row_version + 1,
    )


def prepare_evidence_acceptance(
    command: AcceptEvidenceCommand, context: AcceptanceContext, *, now: datetime
) -> EvidenceAcceptancePlan:
    case, request, reviewer = context.case, context.request, context.reviewer
    if (
        not reviewer.reviewer_active
        or not reviewer.reviewer_verified
        or not reviewer.can_read_assigned
        or not reviewer.can_comment_assigned
        or not reviewer.reviewer_roles.intersection({"LOAN_OFFICER", "RISK_ANALYST"})
        or reviewer.assigned_reviewer_id != reviewer.reviewer_id
        or reviewer.reviewer_id == case.applicant_user_id
    ):
        raise ReviewConflict("evidence_fulfillment_forbidden")
    now = _aware(now)
    _case_guard(command, case, request, now)
    if (
        reviewer.application_id != case.application_id
        or reviewer.applicant_user_id != case.applicant_user_id
        or reviewer.prior_decision_id != case.prior_decision_id
        or reviewer.policy_id != case.policy_id
        or reviewer.row_version != case.row_version
        or reviewer.application_status != case.application_status
        or reviewer.prior_outcome != case.prior_outcome
        or reviewer.already_resolved
    ):
        raise ReviewConflict("review_state_conflict")
    submission = context.submission
    if (
        command.submission_id != submission.id
        or context.already_accepted
        or not context.content_available
        or submission.application_id != case.application_id
        or submission.request_id != request.id
        or submission.prior_decision_id != case.prior_decision_id
        or submission.policy_id != case.policy_id
        or submission.assessed_kyc_revision != case.assessed_kyc_revision
        or submission.submitted_by != case.applicant_user_id
        or not request.created_at <= submission.submitted_at <= now
        or not _document_matches(submission.document, case, request, now)
    ):
        raise ReviewConflict("evidence_submission_conflict")
    proof = context.verification
    if (
        proof is None
        or proof.id != command.verification_id
        or proof.claim_id != context.latest_claim_id
        or proof.outcome != "VERIFIED"
        or proof.application_id != case.application_id
        or proof.request_id != request.id
        or proof.submission_id != submission.id
        or proof.prior_decision_id != case.prior_decision_id
        or proof.policy_id != case.policy_id
        or proof.document_type != submission.document.document_type
        or proof.subject_reference != submission.document.subject_reference
        or proof.content_sha256 != submission.document.content_sha256
        or proof.started_at < submission.submitted_at
        or proof.completed_at > now
        or proof.lease_until > min(request.expires_at, submission.document.valid_until)
        or proof.claim_version <= submission.next_version
        or proof.completed_version > case.row_version
        or proof.valid_until is None
        or not now < proof.valid_until <= min(request.expires_at, submission.document.valid_until)
    ):
        raise ReviewConflict("fresh_evidence_verification_required")
    return EvidenceAcceptancePlan(
        application_id=case.application_id,
        request_id=request.id,
        submission_id=submission.id,
        verification_id=proof.id,
        claim_id=proof.claim_id,
        prior_decision_id=case.prior_decision_id,
        policy_id=case.policy_id,
        assessed_kyc_revision=case.assessed_kyc_revision,
        accepted_by=reviewer.reviewer_id,
        internal_reason=command.internal_reason,
        accepted_at=now,
        previous_version=case.row_version,
        next_version=case.row_version + 1,
    )
