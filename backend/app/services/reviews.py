"""Database-authoritative review authority and atomic resolution writes.

Never commit or deliver mail here. Callers commit success and roll back errors.
Locks: live actor account(s), application, KYC case.
All review authority mutations take the same application lock as resolution.
"""

from datetime import UTC, datetime, time, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.orm import defer

from app.models import (
    Applicant,
    ApplicationStatusHistory,
    AuditLog,
    DecisionExecution,
    KycCase,
    KycDocument,
    LoanApplication,
    LoanDecision,
    Notification,
    Permission,
    ReviewAssignment,
    ReviewEvent,
    ReviewOverrideGrant,
    ReviewResolution,
    Role,
    RolePermission,
    User,
    UserRole,
)
from app.schemas.reviews import RecordReviewEvent
from app.services.authentication import AuthError, AuthService, Principal
from app.services.manual_review import (
    OverrideGrant,
    ResolutionCommand,
    ResolutionPlan,
    ReviewConflict,
    ReviewContext,
    prepare_resolution,
)
from app.services.review_projection import public_resolution


class ReviewService:
    def __init__(self, auth: AuthService, request_id: str) -> None:
        self.auth = auth
        self.session = auth.session
        self.request_id = request_id

    def _administrator(self, principal: Principal) -> Principal:
        current = self.auth.require_permission(principal, "permission:grant", lock=True)
        self.auth._require_admin(current, "permission:grant")
        return current

    def administrative_cases(
        self,
        principal: Principal,
        page: int = 1,
        page_size: int = 10,
        application_id: UUID | None = None,
    ) -> dict[str, object]:
        self._administrator(principal)
        if not 1 <= page <= 1000000 or not 1 <= page_size <= 100:
            raise AuthError(422, "invalid_pagination", "Pagination is invalid.")
        now = self._now()
        active = (
            select(ReviewOverrideGrant.id)
            .where(
                ReviewOverrideGrant.application_id == LoanApplication.id,
                ReviewOverrideGrant.reviewer_id == ReviewAssignment.reviewer_id,
                ReviewOverrideGrant.revoked_at.is_(None),
                ReviewOverrideGrant.starts_at <= now,
                ReviewOverrideGrant.expires_at > now,
            )
            .order_by(ReviewOverrideGrant.created_at.desc(), ReviewOverrideGrant.id.desc())
            .limit(1)
            .correlate(LoanApplication, ReviewAssignment)
        )
        query = (
            select(
                LoanApplication.id,
                LoanApplication.application_number,
                LoanApplication.row_version,
                ReviewAssignment.reviewer_id,
                User.full_name,
                active.scalar_subquery().label("grant_id"),
                active.with_only_columns(ReviewOverrideGrant.expires_at)
                .scalar_subquery()
                .label("grant_expires_at"),
            )
            .select_from(LoanApplication)
            .join(LoanDecision, LoanDecision.application_id == LoanApplication.id)
            .outerjoin(ReviewAssignment, ReviewAssignment.application_id == LoanApplication.id)
            .outerjoin(User, User.id == ReviewAssignment.reviewer_id)
            .where(
                LoanApplication.status == "MANUAL_REVIEW",
                LoanDecision.outcome == "MANUAL_REVIEW",
                ~select(ReviewResolution.id)
                .where(ReviewResolution.application_id == LoanApplication.id)
                .exists(),
            )
        )
        if application_id is not None:
            query = query.where(LoanApplication.id == application_id)
        total = self.session.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = self.session.execute(
            query.order_by(LoanApplication.created_at, LoanApplication.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).mappings()
        return {
            "items": [
                {
                    "application_id": str(row["id"]),
                    "application_number": row["application_number"],
                    "row_version": row["row_version"],
                    "reviewer_id": str(row["reviewer_id"]) if row["reviewer_id"] else None,
                    "reviewer_name": row["full_name"],
                    "grant_id": str(row["grant_id"]) if row["grant_id"] else None,
                    "grant_expires_at": row["grant_expires_at"].isoformat()
                    if row["grant_expires_at"]
                    else None,
                }
                for row in rows
            ],
            "page": page,
            "page_size": page_size,
            "total": total,
        }

    def eligible_reviewers(
        self, principal: Principal, application_id: UUID, page: int = 1, page_size: int = 20
    ) -> dict[str, object]:
        current = self._administrator(principal)
        if not 1 <= page <= 1000000 or not 1 <= page_size <= 100:
            raise AuthError(422, "invalid_pagination", "Pagination is invalid.")
        loan = self._loan(application_id)
        if loan.status != "MANUAL_REVIEW":
            raise AuthError(404, "not_found", "The open review was not found.")
        owner_id = self.session.scalar(
            select(Applicant.user_id).where(Applicant.id == loan.applicant_id)
        )
        roles = (
            select(UserRole.user_id)
            .join(Role, Role.id == UserRole.role_id)
            .where(UserRole.user_id == User.id, Role.code.in_(("LOAN_OFFICER", "RISK_ANALYST")))
            .exists()
        )
        read = (
            select(UserRole.user_id)
            .join(RolePermission, RolePermission.role_id == UserRole.role_id)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .where(UserRole.user_id == User.id, Permission.code == "review:read_assigned")
            .exists()
        )
        query = select(User).where(
            User.is_active.is_(True),
            User.email_verified.is_(True),
            User.id != owner_id,
            User.id != current.user_id,
            roles,
            read,
        )
        total = self.session.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = self.session.scalars(
            query.order_by(User.full_name, User.id).offset((page - 1) * page_size).limit(page_size)
        )
        return {
            "items": [
                {
                    "id": str(row.id),
                    "full_name": row.full_name,
                    "email": row.email,
                    "roles": self.auth.roles_for_user(row.id),
                }
                for row in rows
            ],
            "page": page,
            "page_size": page_size,
            "total": total,
        }

    def _reader(self, principal: Principal) -> Principal:
        current = self.auth.require_permission(principal, "review:read_assigned", lock=True)
        if not set(current.roles).intersection({"LOAN_OFFICER", "RISK_ANALYST"}):
            raise AuthError(403, "review_forbidden", "This action is not permitted.")
        return current

    def queue(
        self, principal: Principal, page: int, page_size: int, status: str
    ) -> dict[str, object]:
        current = self._reader(principal)
        if (
            not 1 <= page <= 1000000
            or not 1 <= page_size <= 100
            or status not in {"MANUAL_REVIEW", "APPROVED", "REJECTED", "WITHDRAWN"}
        ):
            raise AuthError(422, "invalid_filter", "The queue filters are invalid.")
        query = (
            select(LoanApplication)
            .join(ReviewAssignment, ReviewAssignment.application_id == LoanApplication.id)
            .join(Applicant, Applicant.id == LoanApplication.applicant_id)
            .where(
                ReviewAssignment.reviewer_id == current.user_id,
                Applicant.user_id != current.user_id,
                LoanApplication.status == status,
            )
        )
        total = self.session.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = self.session.scalars(
            query.order_by(LoanApplication.created_at, LoanApplication.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return {
            "items": [
                {
                    "application_id": str(row.id),
                    "application_number": row.application_number,
                    "status": row.status,
                    "row_version": row.row_version,
                }
                for row in rows
            ],
            "page": page,
            "page_size": page_size,
            "total": total,
        }

    def _assigned(
        self,
        principal: Principal,
        application_id: UUID,
        permission: str = "review:read_assigned",
    ) -> tuple[Principal, LoanApplication]:
        current = self._reader(principal)
        if permission not in current.permissions:
            raise AuthError(403, "review_forbidden", "This action is not permitted.")
        loan = self._loan(application_id)
        assignment = self.session.get(ReviewAssignment, application_id, populate_existing=True)
        applicant = self.session.get(Applicant, loan.applicant_id)
        if (
            assignment is None
            or assignment.reviewer_id != current.user_id
            or (applicant is None or applicant.user_id == current.user_id)
        ):
            raise AuthError(404, "not_found", "The review was not found.")
        return current, loan

    def assigned_detail(self, principal: Principal, application_id: UUID) -> dict[str, object]:
        from app.services.decisions import public_decision

        current, loan = self._assigned(principal, application_id)
        decision = self.session.scalar(
            select(LoanDecision).where(LoanDecision.application_id == application_id)
        )
        resolution = self.session.scalar(
            select(ReviewResolution).where(ReviewResolution.application_id == application_id)
        )
        now = self._now()
        grant = self.session.scalar(
            select(ReviewOverrideGrant)
            .where(
                ReviewOverrideGrant.application_id == application_id,
                ReviewOverrideGrant.reviewer_id == current.user_id,
                ReviewOverrideGrant.revoked_at.is_(None),
                ReviewOverrideGrant.starts_at <= now,
                ReviewOverrideGrant.expires_at > now,
            )
            .order_by(ReviewOverrideGrant.created_at.desc(), ReviewOverrideGrant.id.desc())
            .limit(1)
        )
        return {
            "application": {
                "id": str(loan.id),
                "application_number": loan.application_number,
                "status": loan.status,
                "row_version": loan.row_version,
            },
            "decision": public_decision(decision) if decision else None,
            "policy_id": str(decision.policy_id) if decision else None,
            "override_grant": {"id": str(grant.id), "expires_at": grant.expires_at.isoformat()}
            if grant
            else None,
            "resolution": public_resolution(resolution)
            | {
                "internal_reason": resolution.internal_reason,
                "reviewer_id": str(resolution.reviewer_id),
                "grant_id": str(resolution.grant_id),
            }
            if resolution
            else None,
        }

    @staticmethod
    def event_data(row: ReviewEvent) -> dict[str, object]:
        """Staff-only projection; never attach event text to applicant responses."""
        return {
            "id": str(row.id),
            "application_id": str(row.application_id),
            "actor_id": str(row.actor_id),
            "prior_decision_id": str(row.prior_decision_id),
            "policy_id": str(row.policy_id),
            "kind": row.kind,
            "internal_text": row.internal_text,
            "recommended_outcome": row.recommended_outcome,
            "requested_document_type": row.requested_document_type,
            "previous_version": row.previous_version,
            "next_version": row.next_version,
            "created_at": row.created_at,
        }

    def event_history(
        self, principal: Principal, application_id: UUID, page: int = 1, page_size: int = 20
    ) -> dict[str, object]:
        _, loan = self._assigned(principal, application_id)
        if not 1 <= page <= 1000000 or not 1 <= page_size <= 100:
            raise AuthError(422, "invalid_pagination", "Pagination is invalid.")
        query = select(ReviewEvent).where(ReviewEvent.application_id == application_id)
        total = self.session.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = self.session.scalars(
            query.order_by(ReviewEvent.next_version.desc(), ReviewEvent.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return {
            "items": [self.event_data(row) for row in rows],
            "page": page,
            "page_size": page_size,
            "total": total,
            "row_version": loan.row_version,
        }

    def record_event(
        self,
        principal: Principal,
        application_id: UUID,
        expected_version: int,
        body: RecordReviewEvent,
    ) -> ReviewEvent:
        permission = (
            "review:recommend_assigned"
            if body.kind == "RECOMMENDATION"
            else "review:comment_assigned"
        )
        current, loan = self._assigned(principal, application_id, permission)
        if type(expected_version) is not int or expected_version < 1:
            raise AuthError(422, "invalid_revision", "Use a positive application revision.")
        if loan.status != "MANUAL_REVIEW" or loan.row_version != expected_version:
            raise AuthError(409, "review_state_conflict", "The review changed or closed.")
        decision = self.session.scalar(
            select(LoanDecision).where(LoanDecision.application_id == loan.id)
        )
        if decision is None or decision.outcome != "MANUAL_REVIEW":
            raise AuthError(
                409, "review_state_conflict", "The original review decision is unavailable."
            )
        row = ReviewEvent(
            id=uuid4(),
            application_id=loan.id,
            actor_id=current.user_id,
            prior_decision_id=decision.id,
            policy_id=decision.policy_id,
            kind=body.kind,
            internal_text=body.internal_text,
            recommended_outcome=body.recommended_outcome,
            requested_document_type=body.requested_document_type,
            previous_version=expected_version,
            next_version=expected_version + 1,
            created_at=self._now(),
        )
        self.session.add(row)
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
        self._audit(
            current.user_id,
            loan.id,
            "review.event_recorded",
            {
                "event_id": str(row.id),
                "kind": row.kind,
                "previous_version": expected_version,
                "next_version": row.next_version,
            },
        )
        self.session.flush()
        return row

    def _now(self) -> datetime:
        value = self.session.scalar(select(func.clock_timestamp()))
        assert isinstance(value, datetime)
        return value

    def _loan(self, application_id: UUID) -> LoanApplication:
        loan = self.session.scalar(
            select(LoanApplication)
            .where(LoanApplication.id == application_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if loan is None:
            raise AuthError(404, "not_found", "The review was not found.")
        return loan

    def _audit(
        self, actor: UUID, application: UUID, event: str, details: dict[str, object]
    ) -> None:
        self.session.add(
            AuditLog(
                actor_id=actor,
                target_type="loan_application",
                target_id=application,
                event_name=event,
                request_id=self.request_id,
                details=details,
            )
        )

    def assign(
        self,
        principal: Principal,
        application_id: UUID,
        reviewer_id: UUID,
        *,
        replace: bool = False,
        expected_reviewer_id: UUID | None = None,
        check_assignment: bool = False,
    ) -> ReviewAssignment:
        admin, reviewer = self.auth._admin_target(principal, reviewer_id, "permission:grant")
        roles = self.auth.roles_for_user(reviewer.id)
        permissions = self.auth._principal(reviewer, principal.sid).permissions
        loan = self._loan(application_id)
        applicant = self.session.get(Applicant, loan.applicant_id)
        if (
            not reviewer.is_active
            or not reviewer.email_verified
            or not set(roles).intersection({"LOAN_OFFICER", "RISK_ANALYST"})
            or "review:read_assigned" not in permissions
            or applicant is None
            or reviewer.id == applicant.user_id
        ):
            raise AuthError(403, "review_forbidden", "Choose an eligible assigned reviewer.")
        if loan.status != "MANUAL_REVIEW":
            raise AuthError(409, "review_state_conflict", "The application is not open for review.")
        assignment = self.session.get(ReviewAssignment, application_id, populate_existing=True)
        if (
            check_assignment
            and (assignment.reviewer_id if assignment else None) != expected_reviewer_id
        ):
            raise AuthError(
                409, "review_configuration_conflict", "The review configuration changed."
            )
        if assignment is not None and assignment.reviewer_id == reviewer_id:
            return assignment
        if assignment is not None and not replace:
            raise AuthError(409, "assignment_exists", "Replacing a reviewer must be explicit.")
        now = self._now()
        # Reassignment never resurrects authority held by a previous reviewer.
        self.session.execute(
            update(ReviewOverrideGrant)
            .where(
                ReviewOverrideGrant.application_id == application_id,
                ReviewOverrideGrant.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        if assignment is None:
            assignment = ReviewAssignment(
                application_id=application_id, reviewer_id=reviewer_id, assigned_by=admin.user_id
            )
            self.session.add(assignment)
        else:
            assignment.reviewer_id = reviewer_id
            assignment.assigned_by = admin.user_id
            assignment.created_at = now
        self._audit(
            admin.user_id, application_id, "review.assigned", {"reviewer_id": str(reviewer_id)}
        )
        self.session.flush()
        return assignment

    def grant_override(
        self,
        principal: Principal,
        application_id: UUID,
        reviewer_id: UUID,
        *,
        hours: int = 1,
        expected_grant_id: UUID | None = None,
        check_grant: bool = False,
    ) -> ReviewOverrideGrant:
        if type(hours) is not int or not 1 <= hours <= 24:
            raise AuthError(422, "invalid_grant", "Choose one through 24 hours.")
        admin, reviewer = self.auth._admin_target(principal, reviewer_id, "permission:grant")
        loan = self._loan(application_id)
        assignment = self.session.get(ReviewAssignment, application_id, populate_existing=True)
        if (
            admin.user_id == reviewer_id
            or not reviewer.is_active
            or not reviewer.email_verified
            or not set(self.auth.roles_for_user(reviewer_id)).intersection(
                {"LOAN_OFFICER", "RISK_ANALYST"}
            )
            or "review:read_assigned"
            not in self.auth._principal(reviewer, principal.sid).permissions
            or assignment is None
            or assignment.reviewer_id != reviewer_id
        ):
            raise AuthError(
                403, "review_forbidden", "An eligible separate assigned reviewer is required."
            )
        if loan.status != "MANUAL_REVIEW":
            raise AuthError(409, "review_state_conflict", "The review is closed.")
        now = self._now()
        active = self.session.scalar(
            select(ReviewOverrideGrant.id)
            .where(
                ReviewOverrideGrant.application_id == application_id,
                ReviewOverrideGrant.reviewer_id == reviewer_id,
                ReviewOverrideGrant.revoked_at.is_(None),
                ReviewOverrideGrant.starts_at <= now,
                ReviewOverrideGrant.expires_at > now,
            )
            .order_by(ReviewOverrideGrant.created_at.desc(), ReviewOverrideGrant.id.desc())
            .limit(1)
        )
        if check_grant and active != expected_grant_id:
            raise AuthError(
                409, "review_configuration_conflict", "The review configuration changed."
            )
        self.session.execute(
            update(ReviewOverrideGrant)
            .where(
                ReviewOverrideGrant.application_id == application_id,
                ReviewOverrideGrant.reviewer_id == reviewer_id,
                ReviewOverrideGrant.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        grant = ReviewOverrideGrant(
            id=uuid4(),
            application_id=application_id,
            reviewer_id=reviewer_id,
            granted_by=admin.user_id,
            starts_at=now,
            expires_at=now + timedelta(hours=hours),
        )
        self.session.add(grant)
        self._audit(
            admin.user_id, application_id, "review.override_granted", {"grant_id": str(grant.id)}
        )
        self.session.flush()
        return grant

    def revoke_override(self, principal: Principal, application_id: UUID, grant_id: UUID) -> None:
        current = self.auth.require_permission(principal, "permission:grant", lock=True)
        self.auth._require_admin(current, "permission:grant")
        self._loan(application_id)
        grant = self.session.get(ReviewOverrideGrant, grant_id, populate_existing=True)
        if grant is None or grant.application_id != application_id:
            raise AuthError(404, "not_found", "The grant was not found.")
        if grant.revoked_at is None:
            grant.revoked_at = self._now()
            self._audit(
                current.user_id,
                application_id,
                "review.override_revoked",
                {"grant_id": str(grant_id)},
            )
        self.session.flush()

    def resolve(self, principal: Principal, command: ResolutionCommand) -> ResolutionPlan:
        current = self.auth.require_permission(principal, "review:read_assigned", lock=True)
        loan = self._loan(command.application_id)
        assignment = self.session.get(ReviewAssignment, loan.id, populate_existing=True)
        if assignment is None or assignment.reviewer_id != current.user_id:
            raise AuthError(404, "not_found", "The review was not found.")
        decision = self.session.scalar(
            select(LoanDecision).where(LoanDecision.application_id == loan.id)
        )
        if decision is None:
            raise AuthError(409, "review_state_conflict", "The original decision is unavailable.")
        execution = self.session.get(
            DecisionExecution, decision.execution_id, populate_existing=True
        )
        assert execution is not None
        case = self.session.scalar(
            select(KycCase)
            .where(KycCase.application_id == loan.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        documents = list(
            self.session.scalars(
                select(KycDocument)
                .options(defer(KycDocument.encrypted_content, raiseload=True))
                .where(KycDocument.application_id == loan.id)
                .order_by(KycDocument.version, KycDocument.id)
                .execution_options(populate_existing=True)
            )
        )
        latest = {item.document_type: item for item in documents}
        pin = execution.evidence.get("kyc", {})
        snapshot = loan.submission_snapshot or {}
        product = snapshot.get("loan_product", {})
        required = product.get("required_document_types", []) if isinstance(product, dict) else []
        pinned_ids = pin.get("document_ids", [])
        evidence_current = (
            isinstance(required, list)
            and bool(required)
            and set(required) <= set(latest)
            and set(pinned_ids) == {str(item.id) for item in latest.values()}
            and all(item.purged_at is None for item in latest.values())
        )
        now = self._now()  # Wall clock after lock waits, not transaction_timestamp().
        grant = self.session.scalar(
            select(ReviewOverrideGrant)
            .where(
                ReviewOverrideGrant.application_id == loan.id,
                ReviewOverrideGrant.reviewer_id == current.user_id,
                ReviewOverrideGrant.revoked_at.is_(None),
                ReviewOverrideGrant.starts_at <= now,
                ReviewOverrideGrant.expires_at > now,
            )
            .order_by(ReviewOverrideGrant.created_at.desc(), ReviewOverrideGrant.id.desc())
            .limit(1)
        )
        owner = self.session.scalar(
            select(User)
            .join(Applicant, Applicant.user_id == User.id)
            .where(Applicant.id == loan.applicant_id)
        )
        assert owner is not None
        context = ReviewContext(
            application_id=loan.id,
            applicant_user_id=owner.id,
            reviewer_id=current.user_id,
            assigned_reviewer_id=assignment.reviewer_id,
            reviewer_roles=frozenset(current.roles),
            reviewer_active=True,
            reviewer_verified=True,
            can_read_assigned=True,
            application_status=loan.status,
            row_version=loan.row_version,
            prior_decision_id=decision.id,
            prior_outcome=decision.outcome,
            policy_id=decision.policy_id,
            already_resolved=self.session.scalar(
                select(ReviewResolution.id).where(ReviewResolution.application_id == loan.id)
            )
            is not None,
            grant=OverrideGrant(
                id=grant.id,
                reviewer_id=grant.reviewer_id,
                application_id=grant.application_id,
                granted_by=grant.granted_by,
                starts_at=grant.starts_at,
                expires_at=grant.expires_at,
                revoked=False,
            )
            if grant
            else None,
            kyc_status=case.status if case and evidence_current else "NOT_SUBMITTED",
            kyc_revision=case.row_version if case else 0,
            assessed_kyc_revision=pin.get("case_revision", 0),
            kyc_expires_at=min(
                datetime.combine(item.expires_on + timedelta(days=1), time(), UTC)
                for item in latest.values()
            )
            if latest
            else None,
        )
        try:
            plan = prepare_resolution(command, context, now=now)
        except ReviewConflict as error:
            status = 403 if error.code in {"review_forbidden", "override_grant_required"} else 409
            raise AuthError(
                status,
                error.code,
                "The review cannot be resolved with current authority and evidence.",
            ) from None
        resolution_id = uuid4()
        self.session.add(ReviewResolution(id=resolution_id, **plan.model_dump()))
        changed = self.session.scalar(
            update(LoanApplication)
            .where(
                LoanApplication.id == loan.id,
                LoanApplication.row_version == plan.previous_version,
                LoanApplication.status == "MANUAL_REVIEW",
            )
            .values(status=plan.outcome, row_version=plan.next_version)
            .returning(LoanApplication.id)
        )
        if changed != loan.id:
            raise AuthError(409, "review_state_conflict", "The review changed.")
        self.session.add(
            ApplicationStatusHistory(
                application_id=loan.id,
                from_status="MANUAL_REVIEW",
                to_status=plan.outcome,
                actor_id=current.user_id,
                reason_code=plan.public_reason_code,
                request_id=self.request_id,
                occurred_at=now,
            )
        )
        self._audit(
            current.user_id,
            loan.id,
            "review.resolved",
            {
                "resolution_id": str(resolution_id),
                "decision_id": str(decision.id),
                "grant_id": str(plan.grant_id),
                "reason_code": plan.public_reason_code,
            },
        )
        notification = Notification(
            id=uuid4(),
            user_id=owner.id,
            recipient=owner.email,
            template="REVIEW_OUTCOME",
            status="PENDING",
            dedup_key=f"review-outcome:{resolution_id}:{owner.id}",
            payload_encrypted=self.auth.security.encrypt_payload(
                {
                    "purpose": "REVIEW_OUTCOME",
                    "application_id": str(loan.id),
                    "resolution_id": str(resolution_id),
                    "outcome": plan.outcome,
                    "reason_code": plan.public_reason_code,
                    "expires_at": (now + timedelta(days=7)).isoformat(),
                }
            ),
        )
        self.session.add(notification)
        self.session.flush()
        self.auth.notification_ids.append(notification.id)
        return plan
