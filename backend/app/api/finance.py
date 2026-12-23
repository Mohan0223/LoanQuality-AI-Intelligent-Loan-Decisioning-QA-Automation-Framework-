"""Bounded educational calculations and owned immutable submission calculations."""

import copy
from typing import cast
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.api.dependencies import AuthDependencies
from app.schemas.finance import CalculationRequest
from app.services.authentication import AuthError, AuthService, Principal
from app.services.finance import calculate
from app.services.loans import LoanService


def calculation_view(
    calculated: dict[str, object],
    page: int,
    page_size: int,
    paid_installments: int,
    *,
    input_source: str,
    loan_id: UUID | None = None,
    loan_row_version: int | None = None,
    product_version: int | None = None,
    stored_at_submission: bool = False,
) -> dict[str, object]:
    """Page a bounded saved result without changing its full retained schedule."""
    data = copy.deepcopy(calculated)
    schedule = cast(list[dict[str, object]], data["schedule"])
    if paid_installments > len(schedule):
        raise AuthError(422, "invalid_installment", "The installment exceeds this loan's tenure.")
    inputs = cast(dict[str, object], data["inputs"])
    remaining = (
        inputs["principal"]
        if paid_installments == 0
        else schedule[paid_installments - 1]["closing_principal"]
    )
    data.update(
        schedule={
            "items": schedule[(page - 1) * page_size : page * page_size],
            "page": page,
            "page_size": page_size,
            "total": len(schedule),
        },
        remaining_principal={"after_installment": paid_installments, "amount": remaining},
        input_source=input_source,
        loan_id=str(loan_id) if loan_id else None,
        loan_row_version=loan_row_version,
        product_version=product_version,
        stored_at_submission=stored_at_submission,
        assessment_available=False,
    )
    return data


def finance_router(dependencies: AuthDependencies) -> APIRouter:
    router = APIRouter(prefix="/api/v1/loans", tags=["financial calculations"])
    current_principal = dependencies.current_principal
    bound_principal = dependencies.bound_principal
    get_service = dependencies.get_service

    @router.post("/calculate-emi")
    def scenario(
        body: CalculationRequest,
        request: Request,
        page: int = Query(default=1, ge=1, le=1000000),
        page_size: int = Query(default=20, ge=1, le=100),
        paid_installments: int = Query(default=0, ge=0, le=360),
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        auth.require_permission(principal, "product:read")
        calculated = calculate(
            body.principal,
            body.annual_interest_rate,
            body.tenure_months,
            body.monthly_income,
            body.existing_monthly_debt,
            body.monthly_expenses,
            body.processing_fee_percent,
        )
        data = calculation_view(
            calculated, page, page_size, paid_installments, input_source="SCENARIO"
        )
        auth.session.commit()
        return JSONResponse(content={"data": data, "request_id": request.state.request_id})

    @router.get("/{loan_id}/calculation")
    def owned_calculation(
        loan_id: UUID,
        request: Request,
        page: int = Query(default=1, ge=1, le=1000000),
        page_size: int = Query(default=20, ge=1, le=100),
        paid_installments: int = Query(default=0, ge=0, le=360),
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        try:
            result, source, version, product_version, stored = LoanService(
                auth, request.state.request_id
            ).calculation(principal, loan_id)
            data = calculation_view(
                result,
                page,
                page_size,
                paid_installments,
                input_source=source,
                loan_id=loan_id,
                loan_row_version=version,
                product_version=product_version,
                stored_at_submission=stored,
            )
        except AuthError as error:
            if error.persist_changes:
                auth.session.commit()
            else:
                auth.session.rollback()
            raise
        auth.session.commit()
        return JSONResponse(
            content={"data": data, "request_id": request.state.request_id},
            headers={"ETag": f'"{version}"'},
        )

    return router
