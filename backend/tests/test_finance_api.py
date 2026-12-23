"""Financial integration, authority and frozen-result compatibility on PostgreSQL."""

import copy
from datetime import UTC, datetime
from decimal import Decimal
from typing import cast
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import func, select
from test_authentication import AuthAPI, bootstrap, fixture_user, login, safe_error
from test_loans import anyio_backend as anyio_backend
from test_loans import api as api
from test_loans import change, complete, create
from test_loans import owner as owner
from test_loans import sessions as sessions

from app.models import FinancialProfile, IdempotencyRequest, LoanApplication, LoanProduct

pytestmark = pytest.mark.anyio
SCENARIO = {"principal": "100000.00", "annual_interest_rate": "12.0000", "tenure_months": 12}
CALCULATOR = "/api/v1/loans/calculate-emi"


@pytest.mark.parametrize(
    "role", ["APPLICANT", "LOAN_OFFICER", "RISK_ANALYST", "ADMINISTRATOR", "QA_ENGINEER"]
)
async def test_calculator_is_a_protected_product_read_scenario(api: AuthAPI, role: str) -> None:
    _, email = fixture_user(api, role)
    assert (await login(api.client, email)).status_code == 200
    response = await change(api.client, "POST", CALCULATOR, dict(SCENARIO))
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["summary"]["emi"] == "8884.88"
    assert data["summary"]["scheduled_total_repayment"] == "106618.53"
    assert data["input_source"] == "SCENARIO" and data["loan_id"] is None
    assert data["assessment_available"] is False and not data["stored_at_submission"]
    assert response.headers["Cache-Control"] == "no-store"
    with api.sessions() as session:
        assert session.scalar(select(func.count()).select_from(LoanApplication)) == 0


async def test_calculator_requires_authentication_and_bound_csrf(api: AuthAPI) -> None:
    await bootstrap(api.client)
    safe_error(await change(api.client, "POST", CALCULATOR, dict(SCENARIO)), 401)
    _, email = fixture_user(api)
    assert (await login(api.client, email)).status_code == 200
    safe_error(await api.client.post(CALCULATOR, json=SCENARIO), 403)


async def test_openapi_decimal_inputs_require_strings(owner: AuthAPI) -> None:
    document = (await owner.client.get("/api/v1/openapi.json")).json()
    properties = document["components"]["schemas"]["CalculationRequest"]["properties"]
    assert properties["principal"]["type"] == "string"
    assert properties["annual_interest_rate"]["type"] == "string"
    assert properties["processing_fee_percent"]["type"] == "string"


@pytest.mark.parametrize(
    "patch",
    [
        {"principal": 100000.0},
        {"annual_interest_rate": 12.0},
        {"annual_interest_rate": "0.00001"},
        {"annual_interest_rate": "100.0001"},
        {"annual_interest_rate": "-1.00"},
        {"annual_interest_rate": "NaN"},
        {"tenure_months": True},
        {"tenure_months": 0},
        {"tenure_months": 361},
        {"monthly_income": "1000.00"},
        {"processing_fee_percent": "5.0001"},
        {"processing_fee_percent": "-0.0001"},
        {"emi": "0.00"},
        {"verified_credit_score": 900},
        {"status": "APPROVED"},
    ],
)
async def test_scenario_rejects_invalid_types_precision_and_result_injection(
    owner: AuthAPI, patch: dict[str, object]
) -> None:
    safe_error(
        await change(owner.client, "POST", CALCULATOR, {**SCENARIO, **patch}),
        422,
    )


async def test_calculation_paging_and_remaining_principal_are_bounded(owner: AuthAPI) -> None:
    path = CALCULATOR + "?page=2&page_size=5&paid_installments=6"
    response = await change(owner.client, "POST", path, dict(SCENARIO))
    assert response.status_code == 200
    data = response.json()["data"]
    schedule = data["schedule"]
    assert (schedule["page"], schedule["page_size"], schedule["total"]) == (2, 5, 12)
    assert [row["installment"] for row in schedule["items"]] == [6, 7, 8, 9, 10]
    assert data["remaining_principal"]["amount"] == schedule["items"][0]["closing_principal"]
    for query in ("page_size=101", "page=0", "paid_installments=13", "paid_installments=-1"):
        safe_error(
            await change(owner.client, "POST", CALCULATOR + "?" + query, dict(SCENARIO)), 422
        )


async def test_owned_preview_requires_only_complete_calculation_inputs(owner: AuthAPI) -> None:
    loan = await create(owner)
    path = f"/api/v1/loans/{loan['id']}/calculation"
    safe_error(await owner.client.get(path), 422)
    completed = await complete(owner)
    path = f"/api/v1/loans/{completed['id']}/calculation"
    data = (await owner.client.get(path)).json()["data"]
    assert data["input_source"] == "SAVED_DRAFT" and not data["stored_at_submission"]
    assert data["loan_row_version"] == completed["row_version"]
    assert data["inputs"]["annual_interest_rate"] == "12.0000"
    assert data["inputs"]["processing_fee_percent"] == "0.0000"
    assert data["affordability"]["status"] == "ZERO_INCOME_REVIEW"
    detail = (await owner.client.get(f"/api/v1/loans/{completed['id']}")).json()["data"]
    assert detail["row_version"] == completed["row_version"] and detail["status"] == "DRAFT"
    assert detail["submission_snapshot"] is None


async def test_new_submission_freezes_calculation_and_original_replay(owner: AuthAPI) -> None:
    loan = await complete(owner)
    identifier = UUID(str(loan["id"]))
    path = f"/api/v1/loans/{identifier}"
    key = uuid4().hex
    submitted = await change(
        owner.client,
        "POST",
        path + "/submit",
        {"accepted_demo_terms": True},
        cast(int, loan["row_version"]),
        key,
    )
    assert submitted.status_code == 200
    original = submitted.json()["data"]
    snapshot = original["submission_snapshot"]
    assert snapshot["schema_version"] == 2
    assert snapshot["financial_calculation"]["algorithm_version"] == "DEMO-FIN-1"
    recorded = await owner.client.get(path + "/calculation?paid_installments=24")
    assert recorded.status_code == 200
    result = recorded.json()["data"]
    assert result["stored_at_submission"] and result["input_source"] == "FROZEN_SUBMISSION"
    assert result["summary"] == snapshot["financial_calculation"]["summary"]
    assert result["remaining_principal"]["amount"] == "0.00"
    with owner.sessions() as session:
        financial = session.scalars(
            select(FinancialProfile).where(FinancialProfile.application_id == identifier)
        ).one()
        financial.monthly_income = Decimal("999999.99")
        product = session.get(LoanProduct, UUID(original["loan_product"]["id"]))
        assert product is not None
        product.status = "ARCHIVED"
        product.effective_to = datetime.now(UTC)
        session.commit()
    frozen = (await owner.client.get(path + "/calculation?paid_installments=24")).json()["data"]
    assert frozen == result
    withdrawn = await change(
        owner.client,
        "POST",
        path + "/withdraw",
        {"reason": "Synthetic calculation fixture"},
        original["row_version"],
    )
    assert withdrawn.status_code == 200
    replay = await change(
        owner.client,
        "POST",
        path + "/submit",
        {"accepted_demo_terms": True},
        cast(int, loan["row_version"]),
        key,
    )
    assert replay.json()["data"] == original
    assert (await owner.client.get(path + "/calculation")).json()["data"]["stored_at_submission"]


async def test_legacy_submission_recomputes_readonly_without_rewriting_replay(
    owner: AuthAPI,
) -> None:
    loan = await complete(owner)
    identifier = UUID(str(loan["id"]))
    path = f"/api/v1/loans/{identifier}"
    key = uuid4().hex
    submitted = await change(
        owner.client,
        "POST",
        path + "/submit",
        {"accepted_demo_terms": True},
        cast(int, loan["row_version"]),
        key,
    )
    assert submitted.status_code == 200
    legacy = submitted.json()["data"]
    legacy["submission_snapshot"].pop("financial_calculation")
    legacy["submission_snapshot"]["schema_version"] = 1
    with owner.sessions() as session:
        row = session.get(LoanApplication, identifier)
        assert row is not None
        row.submission_snapshot = copy.deepcopy(legacy["submission_snapshot"])
        saved = session.scalars(
            select(IdempotencyRequest).where(
                IdempotencyRequest.resource_id == identifier,
                IdempotencyRequest.idempotency_key == key,
            )
        ).one()
        saved.response_json = copy.deepcopy(legacy)
        session.commit()
    calculated = (await owner.client.get(path + "/calculation")).json()["data"]
    assert calculated["input_source"] == "LEGACY_SUBMISSION_RECOMPUTED"
    assert not calculated["stored_at_submission"]
    assert calculated["inputs"]["monthly_income"] == "0.00"
    assert (await owner.client.get(path)).json()["data"]["submission_snapshot"] == legacy[
        "submission_snapshot"
    ]
    replay = await change(
        owner.client,
        "POST",
        path + "/submit",
        {"accepted_demo_terms": True},
        cast(int, loan["row_version"]),
        key,
    )
    assert replay.json()["data"] == legacy


async def test_other_owner_and_staff_cannot_read_owned_calculations(owner: AuthAPI) -> None:
    loan = await complete(owner)
    _, email = fixture_user(owner)
    async with httpx.AsyncClient(
        transport=owner.client._transport, base_url="http://testserver"
    ) as other:
        await bootstrap(other)
        assert (await login(other, email)).status_code == 200
        safe_error(await other.get(f"/api/v1/loans/{loan['id']}/calculation"), 404)
    _, staff = fixture_user(owner, "ADMINISTRATOR")
    assert (await login(owner.client, staff)).status_code == 200
    safe_error(await owner.client.get(f"/api/v1/loans/{loan['id']}/calculation"), 403)
