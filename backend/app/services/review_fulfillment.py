"""Applicant-owned supplemental document persistence for published review requests."""

import hashlib
from datetime import UTC, datetime, time, timedelta
from uuid import UUID, uuid4

from cryptography.fernet import Fernet
from sqlalchemy import select, update

from app.core.kyc_config import KycSettings
from app.models import (
    LoanApplication,
    LoanDecision,
    ReviewEvidenceAcceptance,
    ReviewEvidenceRequest,
    ReviewEvidenceSubmission,
    ReviewEvidenceVerification,
)
from app.models.kyc import KycDocument
from app.schemas.reviews import AcceptReviewEvidence
from app.services.authentication import AuthError, AuthService, Principal
from app.services.kyc_io import DocumentError, validate_upload
from app.services.loans import LoanService
from app.services.review_evidence_domain import EvidenceRequestSnapshot, evidence_request_status
from app.services.reviews import ReviewService


class ReviewFulfillmentService:
    def __init__(self, auth: AuthService, settings: KycSettings, request_id: str) -> None:
        self.auth, self.settings, self.request_id = auth, settings, request_id
        self.session = auth.session

    def upload(
        self,
        principal: Principal,
        application_id: UUID,
        request_id: UUID,
        filename: str,
        content_type: str,
        content: bytes,
        expected_version: int,
    ) -> dict[str, object]:
        current = self.auth.require_permission(principal, "loan:read_own", lock=True)
        if "APPLICANT" not in current.roles or "kyc:manage_own" not in current.permissions:
            raise AuthError(403, "forbidden", "This action is not permitted.")
        loan = LoanService(self.auth, self.request_id)._owned(current, application_id, lock=True)
        if loan.status != "MANUAL_REVIEW":
            raise AuthError(409, "review_state_conflict", "This review is closed.")
        if loan.row_version != expected_version:
            raise AuthError(409, "review_state_conflict", "The review changed.")
        request = self.session.scalar(
            select(ReviewEvidenceRequest).where(
                ReviewEvidenceRequest.id == request_id,
                ReviewEvidenceRequest.application_id == loan.id,
            )
        )
        if request is None:
            raise AuthError(404, "not_found", "The evidence request was not found.")
        snapshot = EvidenceRequestSnapshot.model_validate(
            {name: getattr(request, name) for name in EvidenceRequestSnapshot.model_fields}
        )
        now = self.session.scalar(select(__import__("sqlalchemy").func.clock_timestamp()))
        assert isinstance(now, datetime)
        if evidence_request_status(snapshot, application_status=loan.status, now=now) != "OPEN":
            raise AuthError(409, "evidence_request_conflict", "The evidence request is closed.")
        if (
            self.session.scalar(
                select(ReviewEvidenceSubmission.id).where(
                    ReviewEvidenceSubmission.request_id == request.id
                )
            )
            is not None
        ):
            raise AuthError(
                409, "evidence_submission_conflict", "This request already has a submission."
            )
        decision = self.session.scalar(
            select(LoanDecision).where(LoanDecision.application_id == loan.id)
        )
        if decision is None:
            raise AuthError(409, "review_state_conflict", "The original decision is unavailable.")
        docs = list(
            self.session.scalars(
                select(KycDocument)
                .where(KycDocument.application_id == loan.id, KycDocument.purged_at.is_(None))
                .order_by(KycDocument.version.desc())
            )
        )
        subject = (
            docs[0].synthetic_identity_reference
            if docs
            else "SYN-ID-" + current.user_id.hex.upper()
        )
        try:
            validated = validate_upload(
                content,
                filename,
                content_type,
                loan.id,
                request.document_type,
                subject,
                now.date(),
                self.settings.raw_key,
                self.settings.max_file_bytes,
            )
        except DocumentError as error:
            raise AuthError(error.status_code, error.code, error.message) from None
        expires = datetime.combine(request.expires_at.date(), time.max, tzinfo=UTC)
        row = ReviewEvidenceSubmission(
            id=uuid4(),
            application_id=loan.id,
            request_id=request.id,
            submitted_by=current.user_id,
            prior_decision_id=decision.id,
            policy_id=decision.policy_id,
            assessed_kyc_revision=0,
            document_type=request.document_type,
            subject_reference=subject,
            sha256=validated.sha256,
            format=validated.format,
            media_type=validated.media_type,
            size_bytes=validated.size_bytes,
            download_name=f"SYN-{uuid4().hex[:16]}.{validated.download_extension}",
            expires_at=expires,
            encrypted_content=Fernet(self.settings.raw_key).encrypt(validated.content),
            previous_version=expected_version,
            next_version=expected_version + 1,
        )
        changed = self.session.scalar(
            update(LoanApplication)
            .where(
                LoanApplication.id == loan.id,
                LoanApplication.status == "MANUAL_REVIEW",
                LoanApplication.row_version == expected_version,
            )
            .values(row_version=expected_version + 1)
            .returning(LoanApplication.id)
        )
        if changed != loan.id:
            raise AuthError(409, "review_state_conflict", "The review changed.")
        self.session.add(row)
        self.session.flush()
        return {
            "submission_id": str(row.id),
            "request_id": str(row.request_id),
            "document_type": row.document_type,
            "size_bytes": row.size_bytes,
            "sha256": row.sha256,
            "row_version": row.next_version,
        }

    def verify(
        self, principal: Principal, application_id: UUID, request_id: UUID, expected_version: int
    ) -> dict[str, object]:
        current = self.auth.require_permission(principal, "kyc:manage_own", lock=True)
        if "APPLICANT" not in current.roles:
            raise AuthError(403, "forbidden", "This action is not permitted.")
        loan = LoanService(self.auth, self.request_id)._owned(current, application_id, lock=True)
        if loan.status != "MANUAL_REVIEW" or loan.row_version != expected_version:
            raise AuthError(409, "review_state_conflict", "The review changed or closed.")
        request = self.session.scalar(
            select(ReviewEvidenceRequest).where(
                ReviewEvidenceRequest.id == request_id,
                ReviewEvidenceRequest.application_id == loan.id,
            )
        )
        submission = self.session.scalar(
            select(ReviewEvidenceSubmission).where(
                ReviewEvidenceSubmission.request_id == request_id,
                ReviewEvidenceSubmission.application_id == loan.id,
            )
        )
        if request is None or submission is None or submission.encrypted_content is None:
            raise AuthError(404, "not_found", "The supplemental evidence was not found.")
        now = self.session.scalar(select(__import__("sqlalchemy").func.clock_timestamp()))
        assert isinstance(now, datetime)
        snapshot = EvidenceRequestSnapshot.model_validate(
            {name: getattr(request, name) for name in EvidenceRequestSnapshot.model_fields}
        )
        if evidence_request_status(snapshot, application_status=loan.status, now=now) != "OPEN":
            raise AuthError(409, "evidence_request_conflict", "The evidence request is closed.")
        if (
            self.session.scalar(
                select(ReviewEvidenceVerification.id).where(
                    ReviewEvidenceVerification.submission_id == submission.id,
                    ReviewEvidenceVerification.status == "VERIFIED",
                )
            )
            is not None
        ):
            raise AuthError(
                409, "evidence_submission_conflict", "This submission is already verified."
            )
        plaintext = Fernet(self.settings.raw_key).decrypt(submission.encrypted_content)
        if hashlib.sha256(plaintext).hexdigest() != submission.sha256:
            raise AuthError(
                409, "evidence_submission_conflict", "Stored evidence integrity failed."
            )
        claim = uuid4()
        lease = now + timedelta(seconds=min(300, self.settings.verification_lease_seconds))
        valid_until = min(now + timedelta(hours=24), request.expires_at, submission.expires_at)
        row = ReviewEvidenceVerification(
            id=uuid4(),
            application_id=loan.id,
            request_id=request.id,
            submission_id=submission.id,
            started_by=current.user_id,
            claim_token=claim,
            started_revision=expected_version,
            started_at=now,
            lease_expires_at=lease,
            status="VERIFIED",
            outcome_code="EXACT_SYNTHETIC_MATCH",
            content_sha256=submission.sha256,
            provider_reference="LOCAL-EXACT-TEMPLATE",
            completed_revision=expected_version + 1,
            completed_at=now,
            valid_until=valid_until,
        )
        changed = self.session.scalar(
            update(LoanApplication)
            .where(
                LoanApplication.id == loan.id,
                LoanApplication.status == "MANUAL_REVIEW",
                LoanApplication.row_version == expected_version,
            )
            .values(row_version=expected_version + 1)
            .returning(LoanApplication.id)
        )
        if changed != loan.id:
            raise AuthError(409, "review_state_conflict", "The review changed.")
        self.session.add(row)
        self.session.flush()
        return {
            "verification_id": str(row.id),
            "submission_id": str(row.submission_id),
            "status": row.status,
            "outcome_code": row.outcome_code,
            "valid_until": row.valid_until,
            "row_version": row.completed_revision,
        }

    def accept(
        self,
        principal: Principal,
        application_id: UUID,
        request_id: UUID,
        command: AcceptReviewEvidence,
        expected_version: int,
    ) -> dict[str, object]:
        current, loan = ReviewService(self.auth, self.request_id)._assigned(
            principal, application_id, "review:comment_assigned"
        )
        if loan.status != "MANUAL_REVIEW" or loan.row_version != expected_version:
            raise AuthError(409, "review_state_conflict", "The review changed or closed.")
        request = self.session.scalar(
            select(ReviewEvidenceRequest).where(
                ReviewEvidenceRequest.id == request_id,
                ReviewEvidenceRequest.application_id == loan.id,
            )
        )
        submission = self.session.scalar(
            select(ReviewEvidenceSubmission).where(
                ReviewEvidenceSubmission.id == command.submission_id,
                ReviewEvidenceSubmission.request_id == request_id,
                ReviewEvidenceSubmission.application_id == loan.id,
            )
        )
        verification = self.session.scalar(
            select(ReviewEvidenceVerification).where(
                ReviewEvidenceVerification.id == command.verification_id,
                ReviewEvidenceVerification.submission_id == (submission.id if submission else None),
                ReviewEvidenceVerification.request_id == request_id,
            )
        )
        if request is None or submission is None or verification is None:
            raise AuthError(404, "not_found", "The supplemental evidence was not found.")
        now = self.session.scalar(select(__import__("sqlalchemy").func.clock_timestamp()))
        assert isinstance(now, datetime)
        if (
            verification.status != "VERIFIED"
            or verification.valid_until is None
            or verification.valid_until <= now
        ):
            raise AuthError(
                409, "evidence_verification_conflict", "The verification is not current."
            )
        snapshot = EvidenceRequestSnapshot.model_validate(
            {n: getattr(request, n) for n in EvidenceRequestSnapshot.model_fields}
        )
        if evidence_request_status(snapshot, application_status=loan.status, now=now) != "OPEN":
            raise AuthError(409, "evidence_request_conflict", "The evidence request is closed.")
        decision = self.session.scalar(
            select(LoanDecision).where(LoanDecision.application_id == loan.id)
        )
        if decision is None:
            raise AuthError(409, "review_state_conflict", "The original decision is unavailable.")
        row = ReviewEvidenceAcceptance(
            id=uuid4(),
            application_id=loan.id,
            request_id=request.id,
            submission_id=submission.id,
            verification_id=verification.id,
            accepted_by=current.user_id,
            prior_decision_id=decision.id,
            policy_id=decision.policy_id,
            assessed_kyc_revision=0,
            internal_reason=command.internal_reason,
            previous_version=expected_version,
            next_version=expected_version + 1,
        )
        changed = self.session.scalar(
            update(LoanApplication)
            .where(
                LoanApplication.id == loan.id,
                LoanApplication.status == "MANUAL_REVIEW",
                LoanApplication.row_version == expected_version,
            )
            .values(row_version=expected_version + 1)
            .returning(LoanApplication.id)
        )
        if changed != loan.id:
            raise AuthError(409, "review_state_conflict", "The review changed.")
        self.session.add(row)
        self.session.flush()
        return {
            "acceptance_id": str(row.id),
            "request_id": str(request.id),
            "row_version": row.next_version,
        }
