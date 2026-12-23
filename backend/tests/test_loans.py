"""PostgreSQL loan contracts through HTTP, with rollback-isolated account fixtures."""

import json
from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import func, select
from test_authentication import (
    AuthAPI,
    bootstrap,
    fixture_user,
    login,
    safe_error,
)
from test_authentication import (
    anyio_backend as anyio_backend,
)
from test_authentication import (
    api as api,
)
from test_authentication import (
    sessions as sessions,
)

from app.models import Applicant, ApplicationStatusHistory, AuditLog, LoanApplication, LoanProduct

pytestmark = pytest.mark.anyio
PROFILE = {
    "date_of_birth": "1995-04-12",
    "employment_type": "SALARIED",
    "employment_months": 48,
    "synthetic_phone": "SYN-PHONE-QA1",
    "synthetic_address_reference": "SYN-ADDR-QA1",
}
FINANCIAL = {
    "monthly_income": "0.00",
    "existing_monthly_debt": "1000.00",
    "monthly_expenses": "2000.00",
    "declared_credit_score": 599,
}


async def change(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    body: dict[str, object],
    version: int | str | None = None,
    key: str | None = None,
) -> httpx.Response:
    csrf = client.cookies.get("lqa_csrf") or await bootstrap(client)
    headers = {"Origin": "http://127.0.0.1:5173", "X-CSRF-Token": csrf}
    if version is not None:
        headers["If-Match"] = f'"{version}"' if isinstance(version, int) else version
    if key is not None:
        headers["Idempotency-Key"] = key
    return await client.request(method, path, json=body, headers=headers)


@pytest.fixture
async def owner(api: AuthAPI) -> AuthAPI:
    _, email = fixture_user(api)
    response = await login(api.client, email)
    assert response.status_code == 200
    return api


async def create(owner: AuthAPI, key: str | None = None) -> dict[str, object]:
    response = await change(owner.client, "POST", "/api/v1/loans", {}, key=key or uuid4().hex)
    assert response.status_code == 201
    assert response.headers["ETag"] == '"1"'
    assert response.headers["Cache-Control"] == "no-store"
    return cast(dict[str, object], response.json()["data"])


async def complete(owner: AuthAPI) -> dict[str, object]:
    loan = await create(owner)
    profile = await owner.client.get("/api/v1/applicants/me")
    result = await change(
        owner.client,
        "PATCH",
        "/api/v1/applicants/me",
        dict(PROFILE),
        version=profile.json()["data"]["row_version"],
    )
    assert result.status_code == 200
    products = (await owner.client.get("/api/v1/products")).json()["data"]["items"]
    product = next(item for item in products if item["code"] == "PERSONAL")
    result = await change(
        owner.client,
        "PATCH",
        f"/api/v1/loans/{loan['id']}",
        {
            "loan_product_id": product["id"],
            "requested_amount": "200000.00",
            "tenure_months": 24,
            "purpose": "Synthetic education equipment",
            "financial_profile": FINANCIAL,
            "synthetic_kyc_reference": "SYN-KYC-QA1",
        },
        version=1,
    )
    assert result.status_code == 200
    return cast(dict[str, object], result.json()["data"])


async def test_catalog_profile_and_real_recorded_lifecycle(owner: AuthAPI) -> None:
    products = await owner.client.get("/api/v1/products")
    assert products.status_code == 200
    assert products.json()["data"]["total"] == 5
    profile = await owner.client.get("/api/v1/applicants/me")
    assert profile.headers["ETag"] == '"0"'
    assert profile.json()["data"]["id"] is None
    with owner.sessions() as session:
        assert session.scalar(select(func.count()).select_from(Applicant)) == 0
    loan = await complete(owner)
    identifier = str(loan["id"])
    validated = await change(owner.client, "POST", f"/api/v1/loans/{identifier}/validate", {})
    assert validated.json()["data"] == {"valid": True, "errors": []}
    key = uuid4().hex
    submitted = await change(
        owner.client,
        "POST",
        f"/api/v1/loans/{identifier}/submit",
        {"accepted_demo_terms": True},
        version=cast(int, loan["row_version"]),
        key=key,
    )
    assert submitted.status_code == 200
    data = submitted.json()["data"]
    assert data["status"] == "SUBMITTED" and data["assessment_available"] is False
    assert data["financial_profile"]["monthly_income"] == "0.00"
    assert data["financial_profile"]["declared_credit_score"] == 599
    replay = await change(
        owner.client,
        "POST",
        f"/api/v1/loans/{identifier}/submit",
        {"accepted_demo_terms": True},
        version=cast(int, loan["row_version"]),
        key=key,
    )
    assert replay.json()["data"] == data
    assert replay.headers["Idempotent-Replayed"] == "true"
    assert replay.headers["ETag"] == submitted.headers["ETag"]
    profile = await owner.client.get("/api/v1/applicants/me")
    updated = await change(
        owner.client,
        "PATCH",
        "/api/v1/applicants/me",
        {"employment_months": 60},
        version=profile.json()["data"]["row_version"],
    )
    assert updated.status_code == 200
    detail = (await owner.client.get(f"/api/v1/loans/{identifier}")).json()["data"]
    assert detail["applicant_profile"]["employment_months"] == 48
    reason = "Synthetic withdrawal reason " + "x" * 227
    withdrawn = await change(
        owner.client,
        "POST",
        f"/api/v1/loans/{identifier}/withdraw",
        {"reason": reason},
        version=data["row_version"],
    )
    assert withdrawn.status_code == 200
    assert withdrawn.json()["data"]["status"] == "WITHDRAWN"
    history = (await owner.client.get(f"/api/v1/loans/{identifier}/history")).json()["data"]
    assert [item["to_status"] for item in history["items"]] == ["DRAFT", "SUBMITTED", "WITHDRAWN"]
    assert history["items"][-1]["reason_text"] == reason
    with owner.sessions() as session:
        logs = session.scalars(
            select(AuditLog.details).where(AuditLog.target_id == UUID(identifier))
        )
        private_absent = all(reason not in json.dumps(item) for item in logs)
        assert private_absent
    replay_after_withdraw = await change(
        owner.client,
        "POST",
        f"/api/v1/loans/{identifier}/submit",
        {"accepted_demo_terms": True},
        version=cast(int, loan["row_version"]),
        key=key,
    )
    assert replay_after_withdraw.json()["data"]["status"] == "SUBMITTED"
    assert (await owner.client.get(f"/api/v1/loans/{identifier}")).json()["data"][
        "status"
    ] == "WITHDRAWN"


async def test_profile_and_draft_revisions_do_not_overwrite_newer_data(owner: AuthAPI) -> None:
    profile = await change(owner.client, "PATCH", "/api/v1/applicants/me", dict(PROFILE), version=0)
    assert profile.status_code == 200 and profile.headers["ETag"] == '"1"'
    safe_error(
        await change(
            owner.client, "PATCH", "/api/v1/applicants/me", {"employment_months": 55}, version=0
        ),
        409,
    )
    loan = await create(owner)
    identifier = str(loan["id"])
    first = await change(
        owner.client, "PATCH", f"/api/v1/loans/{identifier}", {"purpose": "Saved first"}, version=1
    )
    assert first.status_code == 200
    safe_error(
        await change(
            owner.client,
            "PATCH",
            f"/api/v1/loans/{identifier}",
            {"purpose": "Stale writer"},
            version=1,
        ),
        409,
    )
    assert (await owner.client.get(f"/api/v1/loans/{identifier}")).json()["data"][
        "purpose"
    ] == "Saved first"


@pytest.mark.parametrize(
    "value",
    [10000.0, True, "NaN", "Infinity", "1e4", "-10000", "10000.001", "100000000000000000.00"],
)
async def test_money_rejects_bad_type_precision_and_range(owner: AuthAPI, value: object) -> None:
    loan = await create(owner)
    safe_error(
        await change(
            owner.client,
            "PATCH",
            f"/api/v1/loans/{loan['id']}",
            {"requested_amount": value},
            version=1,
        ),
        422,
    )


@pytest.mark.parametrize(
    "body",
    [
        {"status": "APPROVED"},
        {"applicant_id": str(uuid4())},
        {"row_version": 99},
        {"verified_credit_score": 900},
        {"annual_interest_rate": "0.00"},
    ],
)
async def test_application_mass_assignment_is_rejected(
    owner: AuthAPI, body: dict[str, object]
) -> None:
    loan = await create(owner)
    safe_error(
        await change(owner.client, "PATCH", f"/api/v1/loans/{loan['id']}", body, version=1), 422
    )


@pytest.mark.parametrize("birth", ["2030-01-01", "2020-01-01", "1900-01-01", "2026-02-30"])
async def test_invalid_applicant_age_or_date_is_rejected(owner: AuthAPI, birth: str) -> None:
    safe_error(
        await change(
            owner.client, "PATCH", "/api/v1/applicants/me", {"date_of_birth": birth}, version=0
        ),
        422,
    )


async def test_product_limits_and_current_availability_are_enforced(owner: AuthAPI) -> None:
    loan = await complete(owner)
    path = f"/api/v1/loans/{loan['id']}"
    version = cast(int, loan["row_version"])
    safe_error(
        await change(owner.client, "PATCH", path, {"requested_amount": "500000.01"}, version), 422
    )
    safe_error(await change(owner.client, "PATCH", path, {"tenure_months": 61}, version), 422)
    product = cast(dict[str, object], loan["loan_product"])
    with owner.sessions() as session:
        row = session.get(LoanProduct, UUID(str(product["id"])))
        assert row is not None
        row.status = "ARCHIVED"
        row.effective_to = datetime.now(UTC)
        session.commit()
    validation = await change(owner.client, "POST", path + "/validate", {})
    assert not validation.json()["data"]["valid"]
    safe_error(
        await change(
            owner.client,
            "POST",
            path + "/submit",
            {"accepted_demo_terms": True},
            version,
            uuid4().hex,
        ),
        422,
    )


async def test_idempotent_creation_and_terminal_state(owner: AuthAPI) -> None:
    key = uuid4().hex
    loan = await create(owner, key)
    replay = await change(owner.client, "POST", "/api/v1/loans", {}, key=key)
    assert replay.json()["data"] == loan and replay.headers["Idempotent-Replayed"] == "true"
    product = (await owner.client.get("/api/v1/products")).json()["data"]["items"][0]
    safe_error(
        await change(
            owner.client, "POST", "/api/v1/loans", {"loan_product_id": product["id"]}, key=key
        ),
        409,
    )
    with owner.sessions() as session:
        assert session.scalar(select(func.count()).select_from(LoanApplication)) == 1
        assert session.scalar(select(func.count()).select_from(ApplicationStatusHistory)) == 1
    path = f"/api/v1/loans/{loan['id']}"
    withdrawn = await change(
        owner.client, "POST", path + "/withdraw", {"reason": "Synthetic cancel"}, 1
    )
    assert withdrawn.status_code == 200
    safe_error(await change(owner.client, "PATCH", path, {"purpose": "Reopen"}, 2), 409)
    safe_error(
        await change(
            owner.client, "POST", path + "/submit", {"accepted_demo_terms": True}, 2, uuid4().hex
        ),
        409,
    )


async def test_incomplete_draft_validate_and_submit(owner: AuthAPI) -> None:
    loan = await create(owner)
    path = f"/api/v1/loans/{loan['id']}"
    validation = await change(owner.client, "POST", path + "/validate", {})
    assert validation.status_code == 200 and not validation.json()["data"]["valid"]
    safe_error(
        await change(
            owner.client, "POST", path + "/submit", {"accepted_demo_terms": True}, 1, uuid4().hex
        ),
        422,
    )
    detail = (await owner.client.get(path)).json()["data"]
    assert detail["status"] == "DRAFT" and detail["row_version"] == 1


@pytest.mark.parametrize("role", ["ADMINISTRATOR", "QA_ENGINEER", "LOAN_OFFICER", "RISK_ANALYST"])
async def test_staff_roles_do_not_gain_applicant_data_authority(api: AuthAPI, role: str) -> None:
    _, email = fixture_user(api, role)
    assert (await login(api.client, email)).status_code == 200
    assert (await api.client.get("/api/v1/products")).status_code == 200
    safe_error(await api.client.get("/api/v1/loans"), 403)
    safe_error(await change(api.client, "POST", "/api/v1/loans", {}, key=uuid4().hex), 403)


async def test_other_applicant_cannot_read_or_change_an_application(owner: AuthAPI) -> None:
    loan = await create(owner)
    _, email = fixture_user(owner)
    async with httpx.AsyncClient(
        transport=owner.client._transport, base_url="http://testserver"
    ) as other:
        await bootstrap(other)
        assert (await login(other, email)).status_code == 200
        path = f"/api/v1/loans/{loan['id']}"
        safe_error(await other.get(path), 404)
        safe_error(await other.get(path + "/history"), 404)
        safe_error(await change(other, "PATCH", path, {"purpose": "Foreign"}, 1), 404)
        assert (await other.get("/api/v1/loans")).json()["data"]["total"] == 0


async def test_required_headers_csrf_pagination_and_filters(owner: AuthAPI) -> None:
    safe_error(await change(owner.client, "POST", "/api/v1/loans", {}), 400)
    safe_error(await change(owner.client, "POST", "/api/v1/loans", {}, key="bad key"), 422)
    loan = await create(owner)
    path = f"/api/v1/loans/{loan['id']}"
    safe_error(await change(owner.client, "PATCH", path, {"purpose": "Missing"}), 428)
    safe_error(await change(owner.client, "PATCH", path, {"purpose": "Weak"}, 'W/"1"'), 422)
    safe_error(await owner.client.post(path + "/withdraw", json={"reason": "Forged"}), 403)
    safe_error(await owner.client.get("/api/v1/loans?page_size=101"), 422)
    safe_error(await owner.client.get("/api/v1/loans?status=NOT_A_STATE"), 422)
    result = await owner.client.get(
        "/api/v1/loans", params={"search": str(loan["application_number"])[-8:], "page_size": 1}
    )
    assert result.json()["data"]["total"] == 1
