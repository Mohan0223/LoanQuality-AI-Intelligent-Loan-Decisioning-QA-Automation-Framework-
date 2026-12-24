"""Explicit public request delivery; uploads and KYC verification remain separate."""

from collections.abc import Callable
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from app.api.dependencies import AuthDependencies
from app.api.loans import REVISION_PARAMETER, _version
from app.models import AuditLog
from app.schemas.loans import LoanBody
from app.schemas.reviews import PublishReviewEvidence
from app.services.authentication import AuthError, AuthService, Principal
from app.services.mailbox import MailDispatcher
from app.services.review_evidence import ReviewEvidenceService
from app.services.review_evidence_domain import CancelEvidenceCommand, PublishEvidenceCommand


def review_evidence_router(dependencies: AuthDependencies, dispatcher: MailDispatcher) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["review evidence requests"])
    current_principal = dependencies.current_principal
    bound_principal = dependencies.bound_principal
    get_service = dependencies.get_service

    def perform(
        auth: AuthService,
        principal: Principal,
        request: Request,
        target: UUID,
        operation: Callable[[], dict[str, object]],
        *,
        status: int = 200,
    ) -> JSONResponse:
        try:
            data = operation()
            auth.session.commit()
        except AuthError as error:
            auth.session.rollback()
            if error.status_code in {403, 404}:
                auth.session.add(
                    AuditLog(
                        actor_id=principal.user_id,
                        event_name="review_evidence.access_denied",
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
        return JSONResponse(
            jsonable_encoder({"data": data, "request_id": request.state.request_id}),
            status_code=status,
            headers={"ETag": f'"{data["row_version"]}"'},
        )

    def version(request: Request) -> int:
        value = _version(request)
        if value < 1:
            raise AuthError(422, "invalid_revision", "Use a positive quoted application revision.")
        return value

    @router.post(
        "/reviews/{application_id}/evidence-requests",
        openapi_extra={"parameters": [REVISION_PARAMETER]},
    )
    def publish(
        application_id: UUID,
        body: PublishReviewEvidence,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        return perform(
            auth,
            principal,
            request,
            application_id,
            lambda: ReviewEvidenceService(auth, request.state.request_id).publish(
                principal,
                PublishEvidenceCommand(
                    application_id=application_id,
                    source_event_id=body.source_event_id,
                    expected_version=version(request),
                    public_instruction=body.public_instruction,
                    valid_for_hours=body.valid_for_hours,
                ),
            ),
            status=201,
        )

    @router.post(
        "/reviews/{application_id}/evidence-requests/{request_id}/cancel",
        openapi_extra={"parameters": [REVISION_PARAMETER]},
    )
    def cancel(
        application_id: UUID,
        request_id: UUID,
        body: LoanBody,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        return perform(
            auth,
            principal,
            request,
            application_id,
            lambda: ReviewEvidenceService(auth, request.state.request_id).cancel(
                principal,
                CancelEvidenceCommand(
                    application_id=application_id,
                    request_id=request_id,
                    expected_version=version(request),
                ),
            ),
        )

    @router.get("/reviews/{application_id}/evidence-requests")
    def assigned_history(
        application_id: UUID,
        request: Request,
        page: int = Query(default=1, ge=1, le=1000000),
        page_size: int = Query(default=20, ge=1, le=100),
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        return perform(
            auth,
            principal,
            request,
            application_id,
            lambda: ReviewEvidenceService(auth, request.state.request_id).history(
                principal, application_id, page, page_size
            ),
        )

    @router.get("/loans/{application_id}/evidence-requests")
    def owned_history(
        application_id: UUID,
        request: Request,
        page: int = Query(default=1, ge=1, le=1000000),
        page_size: int = Query(default=20, ge=1, le=100),
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        return perform(
            auth,
            principal,
            request,
            application_id,
            lambda: ReviewEvidenceService(auth, request.state.request_id).history(
                principal, application_id, page, page_size, applicant=True
            ),
        )

    return router
