"""Applicant-owned supplemental upload; verification and acceptance remain separate."""

import asyncio
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from starlette.requests import ClientDisconnect

from app.api.dependencies import AuthDependencies
from app.api.loans import REVISION_PARAMETER, _version
from app.core.kyc_config import KycSettings
from app.models import AuditLog
from app.schemas.reviews import AcceptReviewEvidence
from app.services.authentication import AuthError, AuthService, Principal
from app.services.review_fulfillment import ReviewFulfillmentService


def review_fulfillment_router(dependencies: AuthDependencies, settings: KycSettings) -> APIRouter:
    router = APIRouter(prefix="/api/v1/loans", tags=["review evidence fulfillment"])
    get_service, bound = dependencies.get_service, dependencies.bound_principal

    @router.post(
        "/{application_id}/evidence-requests/{request_id}/submission",
        openapi_extra={"parameters": [REVISION_PARAMETER]},
    )
    async def upload(
        application_id: UUID,
        request_id: UUID,
        request: Request,
        principal: Principal = Depends(bound),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        expected = _version(request)
        filename = request.headers.get("X-File-Name", "")
        content_type = request.headers.get("Content-Type", "")
        data = bytearray()
        try:
            async with asyncio.timeout(settings.upload_timeout_seconds):
                async for chunk in request.stream():
                    if len(data) + len(chunk) > settings.max_file_bytes:
                        raise AuthError(
                            413,
                            "document_too_large",
                            "The synthetic document exceeds the configured size limit.",
                        )
                    data.extend(chunk)
        except TimeoutError:
            raise AuthError(408, "upload_timeout", "The upload did not complete in time.") from None
        except ClientDisconnect:
            raise AuthError(400, "upload_interrupted", "The upload was interrupted.") from None
        try:
            result = ReviewFulfillmentService(auth, settings, request.state.request_id).upload(
                principal, application_id, request_id, filename, content_type, bytes(data), expected
            )
            auth.session.commit()
        except AuthError as error:
            auth.session.rollback()
            if error.status_code in {403, 404}:
                auth.session.add(
                    AuditLog(
                        actor_id=principal.user_id,
                        event_name="review_fulfillment.access_denied",
                        target_type="loan_application",
                        target_id=application_id,
                        request_id=request.state.request_id,
                        details={"code": error.code},
                    )
                )
                auth.session.commit()
            raise
        except Exception:
            auth.session.rollback()
            raise
        return JSONResponse(
            jsonable_encoder({"data": result, "request_id": request.state.request_id}),
            status_code=201,
            headers={"ETag": f'"{result["row_version"]}"'},
        )

    @router.post(
        "/{application_id}/evidence-requests/{request_id}/verification",
        openapi_extra={"parameters": [REVISION_PARAMETER]},
    )
    def verify(
        application_id: UUID,
        request_id: UUID,
        request: Request,
        principal: Principal = Depends(bound),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        try:
            result = ReviewFulfillmentService(auth, settings, request.state.request_id).verify(
                principal, application_id, request_id, _version(request)
            )
            auth.session.commit()
        except AuthError:
            auth.session.rollback()
            raise
        except Exception:
            auth.session.rollback()
            raise
        return JSONResponse(
            jsonable_encoder({"data": result, "request_id": request.state.request_id}),
            status_code=200,
            headers={"ETag": f'"{result["row_version"]}"'},
        )

    @router.post(
        "/{application_id}/evidence-requests/{request_id}/acceptance",
        openapi_extra={"parameters": [REVISION_PARAMETER]},
    )
    def accept(
        application_id: UUID,
        request_id: UUID,
        body: AcceptReviewEvidence,
        request: Request,
        principal: Principal = Depends(bound),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        try:
            result = ReviewFulfillmentService(auth, settings, request.state.request_id).accept(
                principal, application_id, request_id, body, _version(request)
            )
            auth.session.commit()
        except Exception:
            auth.session.rollback()
            raise
        return JSONResponse(
            jsonable_encoder({"data": result, "request_id": request.state.request_id}),
            headers={"ETag": f'"{result["row_version"]}"'},
        )

    return router
