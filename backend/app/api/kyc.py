"""Private synthetic evidence; authenticate before consuming the raw upload stream."""

import asyncio
from collections.abc import Callable
from typing import TypeVar
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from app.api.dependencies import AuthDependencies
from app.api.loans import IDEMPOTENCY_PARAMETER, REVISION_PARAMETER, _idempotency_key, _version
from app.core.kyc_config import KycSettings
from app.schemas.kyc import DocumentFormat, DocumentMetadata, DocumentType, KycRequest
from app.services.authentication import AuthError, AuthService, Principal
from app.services.kyc import KycResult, KycService
from app.services.kyc_io import DocumentError

T = TypeVar("T")
BINARY_CONTENT = {
    media_type: {"schema": {"type": "string", "format": "binary"}}
    for media_type in ("application/pdf", "image/png", "image/jpeg")
}
UPLOAD_SCHEMA = {
    "parameters": [
        REVISION_PARAMETER,
        IDEMPOTENCY_PARAMETER,
        {"name": "X-File-Name", "in": "header", "required": True, "schema": {"type": "string"}},
    ],
    "requestBody": {"required": True, "content": BINARY_CONTENT},
}


def kyc_router(dependencies: AuthDependencies, settings: KycSettings) -> APIRouter:
    router = APIRouter(prefix="/api/v1/kyc", tags=["synthetic KYC"])
    get_service = dependencies.get_service
    current_principal = dependencies.current_principal
    bound_principal = dependencies.bound_principal

    def service(auth: AuthService, request: Request) -> KycService:
        return KycService(auth, settings, request.state.request_id)

    def perform(auth: AuthService, operation: Callable[[], T]) -> T:
        try:
            result = operation()
        except DocumentError as error:
            auth.session.rollback()
            raise AuthError(error.status_code, error.code, error.message) from None
        except AuthError as error:
            if error.persist_changes:
                auth.session.commit()
            else:
                auth.session.rollback()
            raise
        auth.session.commit()
        return result

    def response(request: Request, result: KycResult) -> JSONResponse:
        envelope: dict[str, object] = {
            "data": result.payload,
            "request_id": request.state.request_id,
        }
        if result.http_status == 503:
            envelope["error"] = {
                "code": "kyc_provider_unavailable",
                "message": "Verification could not complete. Review status before retrying.",
            }
        return JSONResponse(
            status_code=result.http_status,
            content=envelope,
            headers={
                "ETag": f'"{result.version}"',
                "Idempotent-Replayed": str(result.replayed).lower(),
            },
        )

    def metadata(
        document_type: DocumentType,
        synthetic_identity_reference: str,
        expires_on: str,
        format: DocumentFormat,
    ) -> DocumentMetadata:
        try:
            return DocumentMetadata.model_validate(
                {
                    "document_type": document_type,
                    "synthetic_identity_reference": synthetic_identity_reference,
                    "expires_on": expires_on,
                    "format": format,
                }
            )
        except ValidationError:
            raise AuthError(
                422, "validation_error", "Review the synthetic document metadata."
            ) from None

    def attachment(data: tuple[bytes, str, str]) -> Response:
        content, media_type, filename = data
        return Response(
            content,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @router.get("/{application_id}/status")
    def status(
        application_id: UUID,
        request: Request,
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        return response(
            request, perform(auth, lambda: service(auth, request).status(principal, application_id))
        )

    @router.get("/{application_id}/templates/{document_type}")
    def template(
        application_id: UUID,
        document_type: DocumentType,
        request: Request,
        synthetic_identity_reference: str = Query(min_length=8, max_length=50),
        expires_on: str = Query(min_length=10, max_length=10),
        format: DocumentFormat = Query(default="pdf"),
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> Response:
        body = metadata(document_type, synthetic_identity_reference, expires_on, format)
        return attachment(
            perform(auth, lambda: service(auth, request).template(principal, application_id, body))
        )

    @router.post("/{application_id}/documents", status_code=201, openapi_extra=UPLOAD_SCHEMA)
    async def upload(
        application_id: UUID,
        request: Request,
        document_type: DocumentType = Query(),
        synthetic_identity_reference: str = Query(min_length=8, max_length=50),
        expires_on: str = Query(min_length=10, max_length=10),
        format: DocumentFormat = Query(),
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        expected, key = _version(request), _idempotency_key(request)
        body = metadata(document_type, synthetic_identity_reference, expires_on, format)
        manager = service(auth, request)
        # No File/Form parameter: FastAPI must not parse/spool evidence before
        # authentication, bound CSRF and ownership checks have completed.
        await run_in_threadpool(perform, auth, lambda: manager.authorize(principal, application_id))
        filename = request.headers.get("X-File-Name", "")
        media_type = request.headers.get("Content-Type", "")
        declared = request.headers.get("Content-Length")
        if declared is not None:
            if not declared.isascii() or not declared.isdecimal():
                raise AuthError(400, "invalid_upload", "The upload length is invalid.")
            if int(declared) > settings.max_file_bytes:
                raise AuthError(
                    413,
                    "document_too_large",
                    "The synthetic document exceeds the configured size limit.",
                )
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
        if declared is not None and int(declared) != len(data):
            raise AuthError(400, "invalid_upload", "The upload length did not match the body.")
        result = await run_in_threadpool(
            perform,
            auth,
            lambda: manager.upload(
                principal, application_id, body, filename, media_type, bytes(data), expected, key
            ),
        )
        return response(request, result)

    @router.get("/{application_id}/documents")
    def documents(
        application_id: UUID,
        request: Request,
        page: int = Query(default=1, ge=1, le=1000000),
        page_size: int = Query(default=20, ge=1, le=100),
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        data = perform(
            auth,
            lambda: service(auth, request).list_documents(
                principal, application_id, page, page_size
            ),
        )
        return JSONResponse(content={"data": data, "request_id": request.state.request_id})

    @router.get("/{application_id}/documents/{document_id}")
    def document(
        application_id: UUID,
        document_id: UUID,
        request: Request,
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> Response:
        return attachment(
            perform(
                auth,
                lambda: service(auth, request).download(principal, application_id, document_id),
            )
        )

    @router.post(
        "/{application_id}/verify",
        openapi_extra={"parameters": [REVISION_PARAMETER, IDEMPOTENCY_PARAMETER]},
    )
    def verify(
        application_id: UUID,
        body: KycRequest,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        return response(
            request,
            perform(
                auth,
                lambda: service(auth, request).verify(
                    principal, application_id, _version(request), _idempotency_key(request)
                ),
            ),
        )

    @router.post(
        "/{application_id}/retry",
        openapi_extra={"parameters": [REVISION_PARAMETER, IDEMPOTENCY_PARAMETER]},
    )
    def retry(
        application_id: UUID,
        body: KycRequest,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        return response(
            request,
            perform(
                auth,
                lambda: service(auth, request).verify(
                    principal,
                    application_id,
                    _version(request),
                    _idempotency_key(request),
                    retry=True,
                ),
            ),
        )

    @router.get("/{application_id}/verifications")
    def verifications(
        application_id: UUID,
        request: Request,
        page: int = Query(default=1, ge=1, le=1000000),
        page_size: int = Query(default=20, ge=1, le=100),
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        data = perform(
            auth, lambda: service(auth, request).history(principal, application_id, page, page_size)
        )
        return JSONResponse(content={"data": data, "request_id": request.state.request_id})

    return router
