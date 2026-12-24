"""Assigned-only review reads and CSRF-bound administrative/resolution writes."""

from collections.abc import Callable
from typing import Literal, TypeVar
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.api.dependencies import AuthDependencies
from app.api.loans import REVISION_PARAMETER, _version
from app.models import AuditLog, ReviewResolution
from app.schemas.loans import LoanBody
from app.schemas.reviews import AssignReview, GrantReviewOverride, RecordReviewEvent, ResolveReview
from app.services.authentication import AuthError, AuthService, Principal
from app.services.mailbox import MailDispatcher
from app.services.manual_review import ResolutionCommand
from app.services.review_projection import public_resolution
from app.services.reviews import ReviewService

T = TypeVar("T")


def review_router(dependencies: AuthDependencies, dispatcher: MailDispatcher) -> APIRouter:
    router = APIRouter(prefix="/api/v1/reviews", tags=["assigned manual review"])
    get_service = dependencies.get_service
    current_principal = dependencies.current_principal
    bound_principal = dependencies.bound_principal

    def perform(
        auth: AuthService,
        principal: Principal,
        request: Request,
        target: UUID | None,
        operation: Callable[[], T],
    ) -> T:
        try:
            data = operation()
            auth.session.commit()
        except AuthError as error:
            auth.session.rollback()
            if error.status_code in {403, 404}:
                auth.session.add(
                    AuditLog(
                        actor_id=principal.user_id,
                        event_name="review.access_denied",
                        target_type="loan_application",
                        target_id=target,
                        request_id=request.state.request_id,
                        details={"code": error.code},
                    )
                )
                auth.session.commit()
            raise
        except Exception:
            auth.session.rollback()
            raise
        for identifier in auth.notification_ids:
            dispatcher.send(identifier)
        return data

    def response(
        request: Request, data: object, status: int = 200, version: int | None = None
    ) -> JSONResponse:
        reply = JSONResponse(
            content=jsonable_encoder({"data": data, "request_id": request.state.request_id}),
            status_code=status,
        )
        if version is not None:
            reply.headers["ETag"] = f'"{version}"'
        return reply

    @router.get("/administration/cases")
    def administration_cases(
        request: Request,
        page: int = Query(default=1, ge=1, le=1000000),
        page_size: int = Query(default=10, ge=1, le=100),
        application_id: UUID | None = None,
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        data = perform(
            auth,
            principal,
            request,
            application_id,
            lambda: ReviewService(auth, request.state.request_id).administrative_cases(
                principal, page, page_size, application_id
            ),
        )
        return response(request, data)

    @router.get("/administration/cases/{application_id}/reviewers")
    def eligible_reviewers(
        application_id: UUID,
        request: Request,
        page: int = Query(default=1, ge=1, le=1000000),
        page_size: int = Query(default=20, ge=1, le=100),
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        data = perform(
            auth,
            principal,
            request,
            application_id,
            lambda: ReviewService(auth, request.state.request_id).eligible_reviewers(
                principal, application_id, page, page_size
            ),
        )
        return response(request, data)

    @router.get("")
    def queue(
        request: Request,
        page: int = Query(default=1, ge=1, le=1000000),
        page_size: int = Query(default=20, ge=1, le=100),
        status: Literal["MANUAL_REVIEW", "APPROVED", "REJECTED", "WITHDRAWN"] = "MANUAL_REVIEW",
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        data = perform(
            auth,
            principal,
            request,
            None,
            lambda: ReviewService(auth, request.state.request_id).queue(
                principal, page, page_size, status
            ),
        )
        return response(request, data)

    @router.get("/{application_id}")
    def detail(
        application_id: UUID,
        request: Request,
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        data = perform(
            auth,
            principal,
            request,
            application_id,
            lambda: ReviewService(auth, request.state.request_id).assigned_detail(
                principal, application_id
            ),
        )
        application = data["application"]
        assert isinstance(application, dict)
        return response(request, data, version=application["row_version"])

    @router.get("/{application_id}/events")
    def events(
        application_id: UUID,
        request: Request,
        page: int = Query(default=1, ge=1, le=1000000),
        page_size: int = Query(default=20, ge=1, le=100),
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        data = perform(
            auth,
            principal,
            request,
            application_id,
            lambda: ReviewService(auth, request.state.request_id).event_history(
                principal, application_id, page, page_size
            ),
        )
        version = data["row_version"]
        assert isinstance(version, int)
        return response(request, data, version=version)

    @router.post("/{application_id}/events", openapi_extra={"parameters": [REVISION_PARAMETER]})
    def record_event(
        application_id: UUID,
        body: RecordReviewEvent,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        def operation() -> dict[str, object]:
            row = ReviewService(auth, request.state.request_id).record_event(
                principal, application_id, _version(request), body
            )
            return {"event": ReviewService.event_data(row), "row_version": row.next_version}

        data = perform(auth, principal, request, application_id, operation)
        version = data["row_version"]
        assert isinstance(version, int)
        return response(request, data, 201, version=version)

    @router.put("/{application_id}/assignment")
    def assign(
        application_id: UUID,
        body: AssignReview,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        def operation() -> dict[str, object]:
            row = ReviewService(auth, request.state.request_id).assign(
                principal,
                application_id,
                body.reviewer_id,
                replace=body.replace,
                expected_reviewer_id=body.expected_reviewer_id,
                check_assignment="expected_reviewer_id" in body.model_fields_set,
            )
            return {
                "application_id": str(row.application_id),
                "reviewer_id": str(row.reviewer_id),
                "assigned_by": str(row.assigned_by),
                "assigned_at": row.created_at,
            }

        return response(request, perform(auth, principal, request, application_id, operation))

    @router.post("/{application_id}/override-grants")
    def grant(
        application_id: UUID,
        body: GrantReviewOverride,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        def operation() -> dict[str, object]:
            row = ReviewService(auth, request.state.request_id).grant_override(
                principal,
                application_id,
                body.reviewer_id,
                hours=body.hours,
                expected_grant_id=body.expected_grant_id,
                check_grant="expected_grant_id" in body.model_fields_set,
            )
            return {
                "id": str(row.id),
                "application_id": str(row.application_id),
                "reviewer_id": str(row.reviewer_id),
                "starts_at": row.starts_at,
                "expires_at": row.expires_at,
            }

        return response(request, perform(auth, principal, request, application_id, operation), 201)

    @router.post("/{application_id}/override-grants/{grant_id}/revoke")
    def revoke(
        application_id: UUID,
        grant_id: UUID,
        body: LoanBody,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        def operation() -> dict[str, object]:
            ReviewService(auth, request.state.request_id).revoke_override(
                principal, application_id, grant_id
            )
            return {"id": str(grant_id), "revoked": True}

        return response(request, perform(auth, principal, request, application_id, operation))

    @router.post("/{application_id}/resolve", openapi_extra={"parameters": [REVISION_PARAMETER]})
    def resolve(
        application_id: UUID,
        body: ResolveReview,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        def operation() -> dict[str, object]:
            version = _version(request)
            if version < 1:
                raise AuthError(
                    422, "invalid_revision", "Use a positive quoted application revision."
                )
            command = ResolutionCommand(
                application_id=application_id,
                expected_version=version,
                prior_decision_id=body.prior_decision_id,
                policy_id=body.policy_id,
                outcome=body.outcome,
                internal_reason=body.internal_reason,
            )
            plan = ReviewService(auth, request.state.request_id).resolve(principal, command)
            row = auth.session.scalars(
                select(ReviewResolution).where(ReviewResolution.application_id == application_id)
            ).one()
            return {
                "application_id": str(application_id),
                "status": plan.outcome,
                "row_version": plan.next_version,
                "manual_resolution": public_resolution(row),
            }

        data = perform(auth, principal, request, application_id, operation)
        version = data["row_version"]
        assert isinstance(version, int)
        return response(request, data, version=version)

    return router
