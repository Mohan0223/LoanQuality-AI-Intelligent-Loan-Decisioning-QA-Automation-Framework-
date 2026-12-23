"""Independent HTTP/SQL evidence for persisted applications, not backend service imports."""

from uuid import uuid4

import psycopg
import pytest
from clients.api import sign_in, write
from fixtures.http import assert_status
from fixtures.http import isolated_auth_target as isolated_auth_target

pytestmark = [pytest.mark.api, pytest.mark.database]


def test_recorded_submission_replay_and_withdrawal_via_runtime_api(isolated_auth_target):
    client = sign_in(isolated_auth_target)
    key = uuid4().hex
    created = write(client, "POST", "/api/v1/loans", {}, key=key)
    assert created.status_code == 201
    loan = created.json()["data"]
    replay = write(client, "POST", "/api/v1/loans", {}, key=key)
    assert replay.json()["data"] == loan
    assert replay.headers["Idempotent-Replayed"] == "true"
    assert client.get("/api/v1/loans").json()["data"]["total"] == 1
    assert_status(
        write(
            client,
            "PATCH",
            "/api/v1/applicants/me",
            {
                "date_of_birth": "1995-03-10",
                "employment_type": "SALARIED",
                "employment_months": 48,
                "synthetic_phone": "SYN-PHONE-HTTP1",
                "synthetic_address_reference": "SYN-ADDR-HTTP1",
            },
            1,
        ),
        200,
    )
    products = client.get("/api/v1/products").json()["data"]["items"]
    product = next(item for item in products if item["code"] == "PERSONAL")
    path = f"/api/v1/loans/{loan['id']}"
    updated = write(
        client,
        "PATCH",
        path,
        {
            "loan_product_id": product["id"],
            "requested_amount": "150000.00",
            "tenure_months": 24,
            "purpose": "Synthetic test equipment",
            "synthetic_kyc_reference": "SYN-KYC-HTTP1",
            "financial_profile": {
                "monthly_income": "60000.00",
                "existing_monthly_debt": "5000.00",
                "monthly_expenses": "15000.00",
                "declared_credit_score": 700,
            },
        },
        1,
    )
    assert updated.status_code == 200
    assert write(client, "POST", path + "/validate", {}).json()["data"]["valid"]
    submit_key = uuid4().hex
    submitted = write(
        client, "POST", path + "/submit", {"accepted_demo_terms": True}, 2, submit_key
    )
    assert submitted.status_code == 200
    data = submitted.json()["data"]
    assert data["status"] == "SUBMITTED" and data["assessment_available"] is False
    again = write(client, "POST", path + "/submit", {"accepted_demo_terms": True}, 2, submit_key)
    assert again.json()["data"] == data
    assert_status(
        write(
            client,
            "POST",
            path + "/withdraw",
            {"reason": "Synthetic API withdrawal"},
            data["row_version"],
        ),
        200,
    )
    history = client.get(path + "/history").json()["data"]
    assert [item["to_status"] for item in history["items"]] == ["DRAFT", "SUBMITTED", "WITHDRAWN"]
    assert history["items"][-1]["reason_text"] == "Synthetic API withdrawal"


def test_stale_revisions_types_and_mass_assignment_fail_without_changes(isolated_auth_target):
    client = sign_in(isolated_auth_target)
    loan = write(client, "POST", "/api/v1/loans", {}, key=uuid4().hex).json()["data"]
    path = f"/api/v1/loans/{loan['id']}"
    assert_status(write(client, "PATCH", path, {"purpose": "First saved value"}, 1), 200)
    assert_status(write(client, "PATCH", path, {"purpose": "Stale value"}, 1), 409)
    assert_status(write(client, "PATCH", path, {"requested_amount": 10000.25}, 2), 422)
    assert_status(write(client, "PATCH", path, {"status": "APPROVED"}, 2), 422)
    detail = client.get(path).json()["data"]
    assert detail["purpose"] == "First saved value" and detail["row_version"] == 2
    assert detail["status"] == "DRAFT"
    assert (
        client.get("/api/v1/loans", params={"search": "%' OR 1=1 --"}).json()["data"]["total"] == 0
    )


def test_runtime_cannot_rewrite_or_delete_saved_idempotency_records(runtime_connection):
    for statement in (
        "UPDATE idempotency_requests SET http_status=200 WHERE false",
        "DELETE FROM idempotency_requests WHERE false",
    ):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            runtime_connection.execute(statement)
        runtime_connection.rollback()
