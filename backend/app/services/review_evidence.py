"""Locked evidence-request persistence; caller commits before local mail dispatch."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import func, select, update

from app.models import (
    Applicant,
    LoanApplication,
    LoanDecision,
    Notification,
    ReviewEvent,
    ReviewEvidenceRequest,
    ReviewEvidenceSubmission,
    ReviewEvidenceVerification,
    ReviewResolution,
    User,
)
from app.services.authentication import AuthError, AuthService, Principal
from app.services.loans import LoanService
from app.services.manual_review import ReviewConflict
from app.services.review_evidence_domain import (
    CancelEvidenceCommand,
    EvidencePublishContext,
    EvidenceRequestSnapshot,
    EvidenceReviewContext,
    PublishEvidenceCommand,
    prepare_evidence_cancellation,
    prepare_evidence_publication,
    public_evidence_request,
)
from app.services.reviews import ReviewService


class ReviewEvidenceService:
    def __init__(self, auth: AuthService, request_id: str) -> None:
        self.auth = auth
        self.session = auth.session
        self.reviews = ReviewService(auth, request_id)

    def _context(self, current: Principal, loan: LoanApplication) -> EvidenceReviewContext:
        decision = self.session.scalar(
            select(LoanDecision).where(LoanDecision.application_id == loan.id)
        )
        applicant = self.session.get(Applicant, loan.applicant_id)
        if decision is None or applicant is None:
            raise AuthError(409, "review_state_conflict", "The original review is unavailable.")
        return EvidenceReviewContext(
            application_id=loan.id,
            applicant_user_id=applicant.user_id,
            reviewer_id=current.user_id,
            assigned_reviewer_id=current.user_id,
            reviewer_roles=frozenset(current.roles),
            reviewer_active=True,
            reviewer_verified=True,
            can_read_assigned="review:read_assigned" in current.permissions,
            can_comment_assigned="review:comment_assigned" in current.permissions,
            application_status=loan.status,
            row_version=loan.row_version,
            prior_decision_id=decision.id,
            prior_outcome=decision.outcome,
            policy_id=decision.policy_id,
            already_resolved=self.session.scalar(
                select(ReviewResolution.id).where(ReviewResolution.application_id == loan.id)
            )
            is not None,
        )

    @staticmethod
    def _snapshot(row: ReviewEvidenceRequest) -> EvidenceRequestSnapshot:
        return EvidenceRequestSnapshot.model_validate(
            {name: getattr(row, name) for name in EvidenceRequestSnapshot.model_fields}
        )

    @classmethod
    def _public(
        cls, row: ReviewEvidenceRequest, loan: LoanApplication, now: datetime
    ) -> dict[str, object]:
        return public_evidence_request(
            cls._snapshot(row), application_status=loan.status, now=now
        ).model_dump(mode="json")

    def _advance(self, loan: LoanApplication, previous: int, following: int) -> None:
        changed = self.session.scalar(
            update(LoanApplication)
            .where(
                LoanApplication.id == loan.id,
                LoanApplication.status == "MANUAL_REVIEW",
                LoanApplication.row_version == previous,
            )
            .values(row_version=following)
            .returning(LoanApplication.id)
        )
        if changed != loan.id:
            raise AuthError(409, "review_state_conflict", "The review changed or closed.")

    def publish(self, principal: Principal, command: PublishEvidenceCommand) -> dict[str, object]:
        current, loan = self.reviews._assigned(
            principal, command.application_id, "review:comment_assigned"
        )
        # Scope before loading private event text; never expose source existence across cases.
        event = self.session.scalar(
            select(ReviewEvent).where(
                ReviewEvent.id == command.source_event_id, ReviewEvent.application_id == loan.id
            )
        )
        if event is None:
            raise AuthError(404, "not_found", "The evidence source was not found.")
        context = EvidencePublishContext.model_validate(
            self._context(current, loan).model_dump()
            | {
                "source_event_id": event.id,
                "source_application_id": event.application_id,
                "source_prior_decision_id": event.prior_decision_id,
                "source_policy_id": event.policy_id,
                "source_kind": event.kind,
                "source_document_type": event.requested_document_type,
                "source_already_published": self.session.scalar(
                    select(ReviewEvidenceRequest.id).where(
                        ReviewEvidenceRequest.source_event_id == event.id
                    )
                )
                is not None,
            }
        )
        now = self.reviews._now()
        try:
            plan = prepare_evidence_publication(command, context, now=now)
        except ReviewConflict as error:
            raise AuthError(
                409, error.code, "The evidence request changed or is unavailable."
            ) from None
        row = ReviewEvidenceRequest(
            id=uuid4(),
            application_id=loan.id,
            source_event_id=event.id,
            publisher_id=plan.publisher_id,
            document_type=plan.document_type,
            public_instruction=plan.public_instruction,
            created_at=plan.created_at,
            expires_at=plan.expires_at,
        )
        applicant = self.session.get(Applicant, loan.applicant_id)
        assert applicant is not None
        owner = self.session.get(User, applicant.user_id)
        if owner is None:
            raise AuthError(409, "review_state_conflict", "The recipient is unavailable.")
        notification = Notification(
            id=uuid4(),
            user_id=owner.id,
            recipient=owner.email,
            template="REVIEW_EVIDENCE_REQUEST",
            status="PENDING",
            dedup_key=f"review-evidence-request:{row.id}:{owner.id}",
            payload_encrypted=self.auth.security.encrypt_payload(
                {
                    "purpose": "REVIEW_EVIDENCE_REQUEST",
                    "application_id": str(loan.id),
                    "request_id": str(row.id),
                    "document_type": plan.document_type,
                    "public_instruction": plan.public_instruction,
                    "expires_at": plan.expires_at.isoformat(),
                }
            ),
        )
        self.session.add_all([row, notification])
        self._advance(loan, plan.previous_version, plan.next_version)
        self.reviews._audit(
            current.user_id,
            loan.id,
            "review.evidence_published",
            {
                "request_id": str(row.id),
                "source_event_id": str(event.id),
                "previous_version": plan.previous_version,
                "next_version": plan.next_version,
            },
        )
        self.session.flush()
        self.auth.notification_ids.append(notification.id)
        return {"request": self._public(row, loan, now), "row_version": plan.next_version}

    def cancel(self, principal: Principal, command: CancelEvidenceCommand) -> dict[str, object]:
        current, loan = self.reviews._assigned(
            principal, command.application_id, "review:comment_assigned"
        )
        row = self.session.scalar(
            select(ReviewEvidenceRequest).where(
                ReviewEvidenceRequest.id == command.request_id,
                ReviewEvidenceRequest.application_id == loan.id,
            )
        )
        if row is None:
            raise AuthError(404, "not_found", "The evidence request was not found.")
        now = self.reviews._now()
        try:
            plan = prepare_evidence_cancellation(
                command, self._context(current, loan), self._snapshot(row), now=now
            )
        except ReviewConflict as error:
            raise AuthError(409, error.code, "The evidence request changed or closed.") from None
        if plan.changed:
            row.cancelled_at, row.cancelled_by = plan.cancelled_at, plan.cancelled_by
            self._advance(loan, plan.previous_version, plan.next_version)
            # A leased/already delivered message cannot be recalled. Public status is authoritative.
            applicant = self.session.get(Applicant, loan.applicant_id)
            assert applicant is not None
            self.session.execute(
                update(Notification)
                .where(
                    Notification.dedup_key
                    == f"review-evidence-request:{row.id}:{applicant.user_id}",
                    Notification.template == "REVIEW_EVIDENCE_REQUEST",
                    Notification.status == "PENDING",
                )
                .values(
                    status="FAILED", payload_encrypted=None, last_error_code="REQUEST_CANCELLED"
                )
            )
            self.reviews._audit(
                current.user_id,
                loan.id,
                "review.evidence_cancelled",
                {
                    "request_id": str(row.id),
                    "previous_version": plan.previous_version,
                    "next_version": plan.next_version,
                },
            )
            self.session.flush()
        return {"request": self._public(row, loan, now), "row_version": plan.next_version}

    def history(
        self,
        principal: Principal,
        application_id: UUID,
        page: int,
        page_size: int,
        *,
        applicant: bool = False,
    ) -> dict[str, object]:
        if applicant:
            loans = LoanService(self.auth, self.reviews.request_id)
            current = loans._actor(principal, "loan:read_own", lock=True)
            loan = loans._owned(current, application_id, lock=True)
        else:
            _, loan = self.reviews._assigned(principal, application_id)
        LoanService._page(page, page_size)
        now = self.reviews._now()
        query = select(ReviewEvidenceRequest).where(ReviewEvidenceRequest.application_id == loan.id)
        total = self.session.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = self.session.scalars(
            query.order_by(ReviewEvidenceRequest.created_at.desc(), ReviewEvidenceRequest.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = []
        for row in rows:
            item = self._public(row, loan, now)
            if not applicant:
                submission = self.session.scalar(
                    select(ReviewEvidenceSubmission).where(
                        ReviewEvidenceSubmission.request_id == row.id
                    )
                )
                verification = self.session.scalar(
                    select(ReviewEvidenceVerification)
                    .where(ReviewEvidenceVerification.request_id == row.id)
                    .order_by(ReviewEvidenceVerification.created_at.desc())
                )
                item.update(
                    {
                        "submission_id": submission.id if submission else None,
                        "submission_status": "SUBMITTED" if submission else None,
                        "verification_id": verification.id if verification else None,
                        "verification_status": verification.status if verification else None,
                        "verification_valid_until": verification.valid_until
                        if verification
                        else None,
                    }
                )
            items.append(item)
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "row_version": loan.row_version,
        }
