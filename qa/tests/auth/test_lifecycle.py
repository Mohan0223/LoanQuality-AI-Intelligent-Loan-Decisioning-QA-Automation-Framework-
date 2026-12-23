"""Independent HTTP lifecycle against an explicitly selected isolated test API.

No backend module or service is imported. Cleanup touches only the randomly named
synthetic account created by this case and notifications addressed to that account.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import httpx
import pytest
from fixtures.accounts import NEW_PASSWORD, PASSWORD
from fixtures.http import assert_authentication_denied, assert_status, delivered_token, mutation
from fixtures.http import isolated_auth_target as isolated_auth_target

pytestmark = [pytest.mark.api, pytest.mark.database]

ORIGIN = "http://127.0.0.1:5173"
PROJECT_ROOT = Path(__file__).resolve().parents[3]


def test_complete_lifecycle_through_independent_http(isolated_auth_target):
    client, email, mailbox, captured = isolated_auth_target
    response = mutation(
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
    )
    assert response.status_code == 201
    private_was_redacted = PASSWORD not in response.text
    assert private_was_redacted
    assert_authentication_denied(
        mutation(client, "POST", "/api/v1/auth/login", {"email": email, "password": PASSWORD})
    )
    token = delivered_token(mailbox, email, "VERIFY_EMAIL", captured)
    assert_status(mutation(client, "POST", "/api/v1/auth/verify-email", {"token": token}), 200)
    response = mutation(
        client, "POST", "/api/v1/auth/login", {"email": email, "password": PASSWORD}
    )
    assert response.status_code == 200
    assert response.json()["data"]["user"]["roles"] == ["APPLICANT"]
    assert "user:manage" not in response.json()["data"]["user"]["permissions"]
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["data"]["email"] == email
    assert client.get("/api/v1/users").status_code == 403
    previous_refresh = client.cookies.get("lqa_refresh")
    assert_status(mutation(client, "POST", "/api/v1/auth/refresh"), 200)
    refresh_rotated = previous_refresh != client.cookies.get("lqa_refresh")
    assert refresh_rotated
    assert_status(mutation(client, "POST", "/api/v1/auth/forgot-password", {"email": email}), 200)
    reset = delivered_token(mailbox, email, "RESET_PASSWORD", captured)
    assert_status(
        mutation(
            client,
            "POST",
            "/api/v1/auth/reset-password",
            {
                "token": reset,
                "new_password": NEW_PASSWORD,
                "new_password_confirmation": NEW_PASSWORD,
            },
        ),
        204,
    )
    assert_authentication_denied(client.get("/api/v1/auth/me"))
    assert_authentication_denied(
        mutation(client, "POST", "/api/v1/auth/login", {"email": email, "password": PASSWORD})
    )
    assert_status(
        mutation(client, "POST", "/api/v1/auth/login", {"email": email, "password": NEW_PASSWORD}),
        200,
    )
    assert_status(mutation(client, "POST", "/api/v1/auth/logout"), 204)
    assert_authentication_denied(client.get("/api/v1/auth/me"))


def test_refresh_replay_revokes_the_family_through_independent_http(isolated_auth_target):
    client, email, mailbox, captured = isolated_auth_target
    response = mutation(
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
    )
    assert response.status_code == 201
    token = delivered_token(mailbox, email, "VERIFY_EMAIL", captured)
    assert_status(mutation(client, "POST", "/api/v1/auth/verify-email", {"token": token}), 200)
    assert_status(
        mutation(client, "POST", "/api/v1/auth/login", {"email": email, "password": PASSWORD}), 200
    )
    previous = client.cookies.get("lqa_refresh")
    assert previous is not None
    assert_status(mutation(client, "POST", "/api/v1/auth/refresh"), 200)
    client.cookies.set("lqa_refresh", previous, domain="127.0.0.1", path="/api/v1/auth")
    assert_authentication_denied(mutation(client, "POST", "/api/v1/auth/refresh"))
    assert_authentication_denied(client.get("/api/v1/auth/me"))


@pytest.mark.parametrize("origin", [None, "https://foreign.example.test"])
def test_browser_mutation_requires_trusted_origin_through_independent_http(
    isolated_auth_target, origin
):
    client, email, _, _ = isolated_auth_target
    response = client.get("/api/v1/auth/csrf")
    assert response.status_code == 200
    headers = {"X-CSRF-Token": response.json()["data"]["csrf_token"]}
    if origin is not None:
        headers["Origin"] = origin
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Independent synthetic authentication fixture",
            "email": email,
            "password": PASSWORD,
            "confirm_password": PASSWORD,
            "accepted_privacy_terms": True,
        },
        headers=headers,
    )
    assert response.status_code == 403
    assert set(response.json()) == {"error", "request_id"}
    assert set(response.json()["error"]) == {"code", "message"}
    private_absent = PASSWORD not in response.text and email not in response.text
    assert private_absent


def test_simultaneous_refresh_is_serialized_through_independent_http(isolated_auth_target):
    client, email, mailbox, captured = isolated_auth_target
    response = mutation(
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
    )
    assert response.status_code == 201
    token = delivered_token(mailbox, email, "VERIFY_EMAIL", captured)
    assert_status(mutation(client, "POST", "/api/v1/auth/verify-email", {"token": token}), 200)
    assert_status(
        mutation(client, "POST", "/api/v1/auth/login", {"email": email, "password": PASSWORD}), 200
    )
    csrf = client.cookies.get("lqa_csrf")
    assert csrf is not None
    barrier = Barrier(2)

    def rotate(refresh_client):
        barrier.wait(timeout=5)
        return refresh_client.post(
            "/api/v1/auth/refresh",
            json={},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )

    with (
        httpx.Client(base_url=client.base_url, cookies=client.cookies, timeout=10) as first,
        httpx.Client(base_url=client.base_url, cookies=client.cookies, timeout=10) as second,
        ThreadPoolExecutor(max_workers=2) as executor,
    ):
        requests = [executor.submit(rotate, refresh_client) for refresh_client in (first, second)]
        responses = [request.result(timeout=15) for request in requests]
        assert sorted(response.status_code for response in responses) == [200, 401]
        # The losing request observes a consumed refresh token and revokes the family,
        # including the access token issued to the request that won the row lock.
        assert_authentication_denied(first.get("/api/v1/auth/me"))
        assert_authentication_denied(second.get("/api/v1/auth/me"))
    assert_authentication_denied(client.get("/api/v1/auth/me"))


def test_forwarded_headers_cannot_split_the_ip_rate_bucket(
    isolated_auth_target, database_connection
):
    client, email, _, _ = isolated_auth_target
    csrf = client.get("/api/v1/auth/csrf").json()["data"]["csrf_token"]
    before = dict(
        database_connection.execute(
            "SELECT bucket_key, attempt_count FROM auth_rate_limits"
        ).fetchall()
    )
    for index in range(3):
        synthetic_email = email.replace("@", f".forwarded{index}@")
        response = client.post(
            "/api/v1/auth/resend-verification",
            json={"email": synthetic_email},
            headers={
                "Origin": ORIGIN,
                "X-CSRF-Token": csrf,
                "X-Forwarded-For": f"198.51.100.{index + 1}",
            },
        )
        assert response.status_code == 200
    after = dict(
        database_connection.execute(
            "SELECT bucket_key, attempt_count FROM auth_rate_limits"
        ).fetchall()
    )
    increments = sorted(
        count - before.get(key, 0) for key, count in after.items() if count > before.get(key, 0)
    )
    # Three separate email buckets and one shared source-IP bucket, even though
    # every request supplies a different forged forwarding address.
    assert increments == [1, 1, 1, 3]
