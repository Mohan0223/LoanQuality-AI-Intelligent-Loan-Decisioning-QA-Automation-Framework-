"""Owned loan management, explicit optimistic revisions and idempotent writes."""

import re
from collections.abc import Callable
from typing import TypeVar
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from app.api.dependencies import AuthDependencies
from app.schemas.loans import (
    ApplicantProfilePatch,
    LoanCreate,
    LoanPatch,
    LoanSubmit,
    LoanWithdraw,
)
from app.services.authentication import AuthError, AuthService, Principal
from app.services.loans import LoanResult, LoanService

T = TypeVar("T")
ETAG_PATTERN = re.compile(r'"(0|[1-9][0-9]{0,9})"')
KEY_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
REVISION_PARAMETER = {
    "name": "If-Match",
    "in": "header",
    "required": True,
    "description": "Copy the quoted ETag from the current resource response.",
    "schema": {"type": "string", "example": '"1"'},
}
IDEMPOTENCY_PARAMETER = {
    "name": "Idempotency-Key",
    "in": "header",
    "required": True,
    "description": "Stable request reference. Reuse only when retrying the same logical operation.",
    "schema": {"type": "string", "minLength": 1, "maxLength": 128},
}


def _version(request: Request) -> int:
    value = request.headers.get("If-Match")
    if value is None:
        raise AuthError(428, "revision_required", "Read the current revision before changing it.")
    match = ETAG_PATTERN.fullmatch(value)
    if match is None or int(match.group(1)) > 2147483647:
        raise AuthError(422, "invalid_revision", "If-Match must contain one quoted revision.")
    return int(match.group(1))


def _idempotency_key(request: Request) -> str:
    key = request.headers.get("Idempotency-Key")
    if key is None:
        raise AuthError(400, "idempotency_key_required", "An Idempotency-Key is required.")
    if KEY_PATTERN.fullmatch(key) is None:
        raise AuthError(422, "invalid_idempotency_key", "The Idempotency-Key format is invalid.")
    return key


def loan_router(dependencies: AuthDependencies) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["loan management"])
    get_service = dependencies.get_service
    current_principal = dependencies.current_principal
    bound_principal = dependencies.bound_principal

    def perform(auth: AuthService, operation: Callable[[], T]) -> T:
        try:
            result = operation()
        except AuthError as error:
            if error.persist_changes:
                auth.session.commit()
            else:
                auth.session.rollback()
            raise
        auth.session.commit()
        return result

    def response(request: Request, data: object, status: int = 200) -> JSONResponse:
        return JSONResponse(
            status_code=status,
            content=jsonable_encoder({"data": data, "request_id": request.state.request_id}),
        )

    def result_response(request: Request, result: LoanResult, status: int = 200) -> JSONResponse:
        result_http = response(request, result.payload, status)
        result_http.headers["ETag"] = f'"{result.version}"'
        result_http.headers["Idempotent-Replayed"] = str(result.replayed).lower()
        return result_http

    @router.get("/products")
    def products(
        request: Request,
        page: int = Query(default=1, ge=1, le=1000000),
        page_size: int = Query(default=20, ge=1, le=100),
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        return response(
            request,
            perform(
                auth,
                lambda: LoanService(auth, request.state.request_id).list_products(
                    principal, page, page_size
                ),
            ),
        )

    @router.get("/products/{product_id}")
    def product(
        product_id: UUID,
        request: Request,
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        return response(
            request,
            perform(
                auth,
                lambda: LoanService(auth, request.state.request_id).get_product(
                    principal, product_id
                ),
            ),
        )

    @router.get("/applicants/me")
    def applicant_profile(
        request: Request,
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        return result_response(
            request,
            perform(
                auth, lambda: LoanService(auth, request.state.request_id).get_profile(principal)
            ),
        )

    @router.patch("/applicants/me", openapi_extra={"parameters": [REVISION_PARAMETER]})
    def update_applicant_profile(
        body: ApplicantProfilePatch,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        expected = _version(request)
        return result_response(
            request,
            perform(
                auth,
                lambda: LoanService(auth, request.state.request_id).update_profile(
                    principal, body, expected, request.state.request_id
                ),
            ),
        )

    @router.post("/loans", status_code=201, openapi_extra={"parameters": [IDEMPOTENCY_PARAMETER]})
    def create_loan(
        body: LoanCreate,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        key = _idempotency_key(request)
        result = perform(
            auth,
            lambda: LoanService(auth, request.state.request_id).create(
                principal, body, key, request.state.request_id
            ),
        )
        result_http = result_response(request, result, 201)
        result_http.headers["Location"] = f"/api/v1/loans/{result.payload['id']}"
        return result_http

    @router.get("/loans")
    def loans(
        request: Request,
        page: int = Query(default=1, ge=1, le=1000000),
        page_size: int = Query(default=20, ge=1, le=100),
        status: str | None = Query(default=None, max_length=30, pattern=r"^[A-Z_]+$"),
        search: str | None = Query(default=None, max_length=100),
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        return response(
            request,
            perform(
                auth,
                lambda: LoanService(auth, request.state.request_id).list(
                    principal, page, page_size, status, search
                ),
            ),
        )

    @router.get("/loans/{loan_id}")
    def loan(
        loan_id: UUID,
        request: Request,
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        return result_response(
            request,
            perform(
                auth, lambda: LoanService(auth, request.state.request_id).get(principal, loan_id)
            ),
        )

    @router.patch("/loans/{loan_id}", openapi_extra={"parameters": [REVISION_PARAMETER]})
    def update_loan(
        loan_id: UUID,
        body: LoanPatch,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        expected = _version(request)
        return result_response(
            request,
            perform(
                auth,
                lambda: LoanService(auth, request.state.request_id).update(
                    principal, loan_id, body, expected, request.state.request_id
                ),
            ),
        )

    @router.post("/loans/{loan_id}/validate")
    def validate_loan(
        loan_id: UUID,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        return response(
            request,
            perform(
                auth,
                lambda: LoanService(auth, request.state.request_id).validate(principal, loan_id),
            ),
        )

    @router.get("/loans/{loan_id}/history")
    def loan_history(
        loan_id: UUID,
        request: Request,
        page: int = Query(default=1, ge=1, le=1000000),
        page_size: int = Query(default=20, ge=1, le=100),
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        return response(
            request,
            perform(
                auth,
                lambda: LoanService(auth, request.state.request_id).history(
                    principal, loan_id, page, page_size
                ),
            ),
        )

    @router.post(
        "/loans/{loan_id}/submit",
        openapi_extra={
            "parameters": [REVISION_PARAMETER, IDEMPOTENCY_PARAMETER],
        },
    )
    def submit_loan(
        loan_id: UUID,
        body: LoanSubmit,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        expected, key = _version(request), _idempotency_key(request)
        return result_response(
            request,
            perform(
                auth,
                lambda: LoanService(auth, request.state.request_id).submit(
                    principal, loan_id, body, key, expected, request.state.request_id
                ),
            ),
        )

    @router.post("/loans/{loan_id}/withdraw", openapi_extra={"parameters": [REVISION_PARAMETER]})
    def withdraw_loan(
        loan_id: UUID,
        body: LoanWithdraw,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        expected = _version(request)
        return result_response(
            request,
            perform(
                auth,
                lambda: LoanService(auth, request.state.request_id).withdraw(
                    principal, loan_id, body, expected, request.state.request_id
                ),
            ),
        )

    return router
