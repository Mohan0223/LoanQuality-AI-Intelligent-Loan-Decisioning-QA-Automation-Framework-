"""Declared-data boundary values through the real HTTP contract and PostgreSQL."""

from calendar import monthrange
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

import pytest
from sqlalchemy import select
from test_authentication import AuthAPI, safe_error
from test_loans import anyio_backend as anyio_backend
from test_loans import api as api
from test_loans import change, create
from test_loans import owner as owner
from test_loans import sessions as sessions

from app.models import Applicant, FinancialProfile, LoanApplication

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize(("age", "accepted"), [(17, False), (18, True), (75, True), (76, False)])
async def test_applicant_age_boundary(owner: AuthAPI, age: int, accepted: bool) -> None:
    initialized = await change(
        owner.client,
        "PATCH",
        "/api/v1/applicants/me",
        {"employment_type": "SALARIED"},
        version=0,
    )
    assert initialized.status_code == 200
    initial = initialized.json()["data"]
    today = datetime.now(UTC).date()
    year = today.year - age
    birth = today.replace(year=year, day=min(today.day, monthrange(year, today.month)[1]))
    response = await change(
        owner.client,
        "PATCH",
        "/api/v1/applicants/me",
        {"date_of_birth": birth.isoformat()},
        version=initial["row_version"],
    )
    if accepted:
        assert response.status_code == 200
    else:
        safe_error(response, 422)
    actual = (await owner.client.get("/api/v1/applicants/me")).json()["data"]
    assert actual["row_version"] == initial["row_version"] + int(accepted)
    assert actual["date_of_birth"] == (birth.isoformat() if accepted else None)
    with owner.sessions() as session:
        persisted = session.get(Applicant, UUID(initial["id"]))
        assert persisted is not None
        assert persisted.row_version == actual["row_version"]
        assert persisted.date_of_birth == (birth if accepted else None)


@pytest.mark.parametrize(
    ("field", "value", "accepted"),
    [
        ("requested_amount", "9999.99", False),
        ("requested_amount", "10000.00", True),
        ("requested_amount", "5000000.00", True),
        ("requested_amount", "5000000.01", False),
        ("tenure_months", 5, False),
        ("tenure_months", 6, True),
        ("tenure_months", 360, True),
        ("tenure_months", 361, False),
    ],
)
async def test_global_loan_boundaries(
    owner: AuthAPI,
    field: Literal["requested_amount", "tenure_months"],
    value: str | int,
    accepted: bool,
) -> None:
    loan = await create(owner)
    path = f"/api/v1/loans/{loan['id']}"
    response = await change(owner.client, "PATCH", path, {field: value}, version=1)
    if accepted:
        assert response.status_code == 200
    else:
        safe_error(response, 422)
    actual = (await owner.client.get(path)).json()["data"]
    assert actual["loan_product"] is None
    assert actual["row_version"] == 1 + int(accepted)
    assert actual[field] == (value if accepted else None)
    with owner.sessions() as session:
        persisted = session.get(LoanApplication, UUID(str(loan["id"])))
        assert persisted is not None
        expected = Decimal(value) if isinstance(value, str) else value
        assert getattr(persisted, field) == (expected if accepted else None)
        assert persisted.row_version == actual["row_version"]


@pytest.mark.parametrize(
    ("score", "accepted"), [(299, False), (300, True), (900, True), (901, False)]
)
async def test_declared_credit_score_boundaries(owner: AuthAPI, score: int, accepted: bool) -> None:
    loan = await create(owner)
    path = f"/api/v1/loans/{loan['id']}"
    response = await change(
        owner.client,
        "PATCH",
        path,
        {"financial_profile": {"declared_credit_score": score}},
        version=1,
    )
    if accepted:
        assert response.status_code == 200
    else:
        safe_error(response, 422)
    actual = (await owner.client.get(path)).json()["data"]
    assert actual["row_version"] == 1 + int(accepted)
    assert actual["financial_profile"]["declared_credit_score"] == (score if accepted else None)
    with owner.sessions() as session:
        financial = session.scalars(
            select(FinancialProfile).where(FinancialProfile.application_id == UUID(str(loan["id"])))
        ).one()
        assert financial.declared_credit_score == (score if accepted else None)


@pytest.mark.parametrize("field", ["monthly_income", "existing_monthly_debt", "monthly_expenses"])
@pytest.mark.parametrize(
    ("value", "accepted"),
    [("0.00", True), ("9999999999999999.99", True), ("10000000000000000.00", False)],
)
async def test_financial_numeric_capacity_and_zero(
    owner: AuthAPI, field: str, value: str, accepted: bool
) -> None:
    loan = await create(owner)
    path = f"/api/v1/loans/{loan['id']}"
    response = await change(
        owner.client, "PATCH", path, {"financial_profile": {field: value}}, version=1
    )
    if accepted:
        assert response.status_code == 200
    else:
        safe_error(response, 422)
    actual = (await owner.client.get(path)).json()["data"]
    assert actual["row_version"] == 1 + int(accepted)
    assert actual["financial_profile"][field] == (value if accepted else None)
    with owner.sessions() as session:
        financial = session.scalars(
            select(FinancialProfile).where(FinancialProfile.application_id == UUID(str(loan["id"])))
        ).one()
        assert getattr(financial, field) == (Decimal(value) if accepted else None)
