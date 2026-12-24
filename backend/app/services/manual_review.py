"""Pure review-resolution preflight; persistence must recheck under database locks.

Inputs describing identity, assignment, grants and evidence are server-loaded facts,
never request-body authority. A returned plan alone grants no write permission.
"""

import unicodedata
from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ReviewModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True, hide_input_in_errors=True)


class ResolutionCommand(ReviewModel):
    application_id: UUID
    prior_decision_id: UUID
    policy_id: UUID
    expected_version: int = Field(ge=1)
    outcome: Literal["APPROVED", "REJECTED"]
    internal_reason: str = Field(min_length=10, max_length=1000, repr=False)

    @field_validator("internal_reason")
    @classmethod
    def valid_reason(cls, value: str) -> str:
        if value != value.strip() or any(unicodedata.category(c).startswith("C") for c in value):
            raise ValueError("Use a trimmed, single-line reason without control characters.")
        return value


class OverrideGrant(ReviewModel):
    id: UUID
    reviewer_id: UUID
    application_id: UUID
    granted_by: UUID
    starts_at: datetime
    expires_at: datetime
    revoked: bool

    @model_validator(mode="after")
    def valid_interval(self) -> Self:
        if self.starts_at.utcoffset() is None or self.expires_at.utcoffset() is None:
            raise ValueError("Grant timestamps must include time zones.")
        if self.expires_at <= self.starts_at or self.granted_by == self.reviewer_id:
            raise ValueError("Use a positive grant interval and a separate grant administrator.")
        return self


class ReviewContext(ReviewModel):
    """Snapshot to be rebuilt from locked, current authoritative rows at commit."""

    application_id: UUID
    applicant_user_id: UUID
    reviewer_id: UUID
    assigned_reviewer_id: UUID | None
    reviewer_roles: frozenset[str]
    reviewer_active: bool
    reviewer_verified: bool
    can_read_assigned: bool
    application_status: str
    row_version: int = Field(ge=1)
    prior_decision_id: UUID
    prior_outcome: str
    policy_id: UUID
    already_resolved: bool
    grant: OverrideGrant | None
    kyc_status: str
    kyc_revision: int = Field(ge=0)
    assessed_kyc_revision: int = Field(ge=0)
    kyc_expires_at: datetime | None

    @field_validator("kyc_expires_at")
    @classmethod
    def aware_expiry(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.utcoffset() is None:
            raise ValueError("KYC expiry must include a time zone.")
        return value


class ReviewConflict(ValueError):
    """A fixed code for mapping to an API error without echoing internal notes."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class ResolutionPlan(ReviewModel):
    application_id: UUID
    prior_decision_id: UUID
    policy_id: UUID
    reviewer_id: UUID
    grant_id: UUID
    previous_version: int
    next_version: int
    outcome: Literal["APPROVED", "REJECTED"]
    public_reason_code: Literal["MANUAL_APPROVAL", "MANUAL_REJECTION"]
    internal_reason: str = Field(repr=False)
    resolved_at: datetime


def prepare_resolution(
    command: ResolutionCommand, context: ReviewContext, *, now: datetime
) -> ResolutionPlan:
    """Validate a proposed resolution without mutating any input or stored decision.

    This is not the transactional authorization boundary. The future service must
    authenticate, lock/reload facts, call this function, then atomically insert the
    resolution/history/audit/notification intent and update the application revision.
    """
    if now.utcoffset() is None:
        raise ValueError("Resolution time must include a time zone.")
    if (
        not context.reviewer_active
        or not context.reviewer_verified
        or not context.can_read_assigned
        or not context.reviewer_roles.intersection({"LOAN_OFFICER", "RISK_ANALYST"})
        or context.assigned_reviewer_id != context.reviewer_id
        or context.applicant_user_id == context.reviewer_id
    ):
        raise ReviewConflict("review_forbidden")
    grant = context.grant
    if (
        grant is None
        or grant.revoked
        or grant.reviewer_id != context.reviewer_id
        or grant.application_id != context.application_id
        or not grant.starts_at <= now < grant.expires_at
    ):
        raise ReviewConflict("override_grant_required")
    if (
        command.application_id != context.application_id
        or command.prior_decision_id != context.prior_decision_id
        or command.policy_id != context.policy_id
        or command.expected_version != context.row_version
        or context.application_status != "MANUAL_REVIEW"
        or context.prior_outcome != "MANUAL_REVIEW"
        or context.already_resolved
    ):
        raise ReviewConflict("review_state_conflict")
    if command.outcome == "APPROVED" and (
        context.kyc_status != "VERIFIED"
        or context.kyc_revision != context.assessed_kyc_revision
        or context.kyc_expires_at is None
        or context.kyc_expires_at <= now
    ):
        raise ReviewConflict("current_verified_kyc_required")
    return ResolutionPlan(
        application_id=context.application_id,
        prior_decision_id=context.prior_decision_id,
        policy_id=context.policy_id,
        reviewer_id=context.reviewer_id,
        grant_id=grant.id,
        previous_version=context.row_version,
        next_version=context.row_version + 1,
        outcome=command.outcome,
        public_reason_code="MANUAL_APPROVAL"
        if command.outcome == "APPROVED"
        else "MANUAL_REJECTION",
        internal_reason=command.internal_reason,
        resolved_at=now,
    )
