"""CSRF/revision-aware live HTTP helpers, without backend imports."""

from uuid import uuid4

from fixtures.accounts import PASSWORD
from fixtures.http import assert_status, delivered_token, mutation
from fixtures.kyc import add_documents, status

CALCULATOR = "/api/v1/loans/calculate-emi"


def write(client, method, path, body, version=None, key=None):
    csrf = client.get("/api/v1/auth/csrf").json()["data"]["csrf_token"]
    headers = {"Origin": "http://127.0.0.1:5173", "X-CSRF-Token": csrf}
    if version is not None:
        headers["If-Match"] = f'"{version}"'
    if key is not None:
        headers["Idempotency-Key"] = key
    return client.request(method, path, json=body, headers=headers)


def sign_in(target):
    client, email, mailbox, captured = target
    assert_status(
        mutation(
            client,
            "POST",
            "/api/v1/auth/register",
            {
                "full_name": "Independent synthetic authentication fixture",
                "email": email,
                "password": PASSWORD,
                "confirm_password": PASSWORD,
                "accepted_privacy_terms": True,
            },
        ),
        201,
    )
    token = delivered_token(mailbox, email, "VERIFY_EMAIL", captured)
    assert_status(mutation(client, "POST", "/api/v1/auth/verify-email", {"token": token}), 200)
    assert_status(
        mutation(client, "POST", "/api/v1/auth/login", {"email": email, "password": PASSWORD}), 200
    )
    return client


def scenario(principal="120000.00", rate="0.0000", months=12, **changes):
    return {
        "principal": principal,
        "annual_interest_rate": rate,
        "tenure_months": months,
        **changes,
    }


def calculate(client, body, **query):
    response = write(
        client,
        "POST",
        CALCULATOR + "?" + "&".join(f"{key}={value}" for key, value in query.items()),
        body,
    )
    assert_status(response, 200)
    assert response.headers["Cache-Control"] == "no-store"
    data = response.json()["data"]
    assert data["assessment_available"] is False
    assert data["input_source"] == "SCENARIO"
    assert data["algorithm_version"] == "DEMO-FIN-1"
    return data


def complete_owned_draft(client):
    product = next(
        item
        for item in client.get("/api/v1/products").json()["data"]["items"]
        if item["code"] == "PERSONAL"
    )
    loan = write(client, "POST", "/api/v1/loans", {}, key=uuid4().hex).json()["data"]
    assert_status(
        write(
            client,
            "PATCH",
            "/api/v1/applicants/me",
            {
                "date_of_birth": "1995-03-10",
                "employment_type": "SALARIED",
                "employment_months": 48,
                "synthetic_phone": "SYN-PHONE-FINQA",
                "synthetic_address_reference": "SYN-ADDR-FINQA",
            },
            1,
        ),
        200,
    )
    path = f"/api/v1/loans/{loan['id']}"
    saved = write(
        client,
        "PATCH",
        path,
        {
            "loan_product_id": product["id"],
            "requested_amount": "100000.00",
            "tenure_months": 12,
            "purpose": "Synthetic finance evidence",
            "synthetic_kyc_reference": "SYN-KYC-FINQA",
            "financial_profile": {
                "monthly_income": "100000.00",
                "existing_monthly_debt": "10000.00",
                "monthly_expenses": "15000.00",
                "declared_credit_score": 700,
            },
        },
        1,
    )
    assert_status(saved, 200)
    return path, saved.json()["data"]


def draft(client):
    products = client.get("/api/v1/products").json()["data"]["items"]
    product = next(item for item in products if item["code"] == "PERSONAL")
    created = write(
        client, "POST", "/api/v1/loans", {"loan_product_id": product["id"]}, key=uuid4().hex
    )
    assert_status(created, 201)
    return created.json()["data"]


def verify(client, application_id, *, key=None, version=None, retry=False):
    if version is None:
        version = status(client, application_id)["row_version"]
    return write(
        client,
        "POST",
        f"/api/v1/kyc/{application_id}/{'retry' if retry else 'verify'}",
        {},
        version,
        key or uuid4().hex,
    )


def history(client, application_id):
    reply = client.get(f"/api/v1/kyc/{application_id}/verifications")
    assert_status(reply, 200)
    return reply.json()["data"]


def ready(target, verified=True):
    client = sign_in(target)
    path, loan = complete_owned_draft(client)
    if verified:
        add_documents(client, loan["id"])
        assert_status(verify(client, loan["id"]), 200)
    return client, path, loan
