"""Strict HTTP inputs; identity, grants, time and application revision are server-bound."""

import unicodedata
from typing import Literal, Self

from pydantic import Field, model_validator

from app.schemas.kyc import DocumentType
from app.schemas.loans import Identifier, LoanBody
from app.services.manual_review import ResolutionCommand


class AssignReview(LoanBody):
    reviewer_id: Identifier
    replace: bool = False
    expected_reviewer_id: Identifier | None = None


class PublishReviewEvidence(LoanBody):
    source_event_id: Identifier
    public_instruction: str = Field(min_length=10, max_length=1000, repr=False)
    valid_for_hours: int = Field(default=72, ge=1, le=168)

    @model_validator(mode="after")
    def valid_instruction(self) -> Self:
        ResolutionCommand.valid_reason(self.public_instruction)
        return self


class AcceptReviewEvidence(LoanBody):
    submission_id: Identifier
    verification_id: Identifier
    internal_reason: str = Field(min_length=10, max_length=1000, repr=False)

    @model_validator(mode="after")
    def valid_reason(self) -> Self:
        ResolutionCommand.valid_reason(self.internal_reason)
        return self


class GrantReviewOverride(LoanBody):
    reviewer_id: Identifier
    hours: int = Field(default=1, ge=1, le=24)
    expected_grant_id: Identifier | None = None


class ResolveReview(LoanBody):
    prior_decision_id: Identifier
    policy_id: Identifier
    outcome: Literal["APPROVED", "REJECTED"]
    internal_reason: str = Field(min_length=10, max_length=1000, repr=False)

    @model_validator(mode="after")
    def valid_reason(self) -> Self:
        ResolutionCommand.valid_reason(self.internal_reason)
        return self


class RecordReviewEvent(LoanBody):
    kind: Literal["COMMENT", "EVIDENCE_REQUEST", "RECOMMENDATION"]
    internal_text: str = Field(min_length=1, max_length=2000, repr=False)
    recommended_outcome: Literal["APPROVED", "REJECTED"] | None = None
    requested_document_type: DocumentType | None = None

    @model_validator(mode="after")
    def valid_event(self) -> Self:
        value = self.internal_text
        if value != value.strip() or any(unicodedata.category(c).startswith("C") for c in value):
            raise ValueError("Use trimmed single-line internal text without control characters.")
        if self.kind != "COMMENT" and len(value) < 10:
            raise ValueError("Provide at least ten characters of internal context.")
        if (self.recommended_outcome is not None) != (self.kind == "RECOMMENDATION"):
            raise ValueError("Only recommendations require a recommended outcome.")
        if (self.requested_document_type is not None) != (self.kind == "EVIDENCE_REQUEST"):
            raise ValueError("Only evidence requests require a document category.")
        return self
