"""Guarded independent HTTP setup and cleanup, also reusable outside Pytest."""

import hashlib
import hmac
import os
import time
from contextlib import contextmanager
from email import policy
from email.parser import BytesParser
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fixtures.loan_cleanup import delete_owned_loans

ORIGIN = "http://127.0.0.1:5173"
PROJECT_ROOT = Path(__file__).resolve().parents[2]


@contextmanager
def isolated_http_target(database_connection):
    base_url = os.environ.get("AUTH_API_BASE_URL", "")
    if base_url != "http://127.0.0.1:8001":
        pytest.fail(
            "AUTH_API_BASE_URL must explicitly select http://127.0.0.1:8001.",
            pytrace=False,
        )
    allowed_mailbox = (PROJECT_ROOT / ".local" / "mail" / "test").resolve()
    mailbox = Path(os.environ.get("AUTH_MAILBOX_DIR", str(allowed_mailbox))).resolve()
    if mailbox != allowed_mailbox and not mailbox.is_relative_to(allowed_mailbox):
        pytest.fail(
            "The mailbox must be inside the isolated test capture directory.", pytrace=False
        )
    email = f"qa.auth.{uuid4().hex}@example.test"
    captured = set()
    with httpx.Client(base_url=base_url, timeout=10.0) as client:
        version = client.get("/api/v1/system/version")
        if version.status_code != 200 or version.json()["data"]["environment"] != "test":
            pytest.fail("Authentication QA requires the test API environment.", pytrace=False)
        ready = client.get("/health/ready")
        if ready.status_code != 200 or ready.json()["data"].get("database") != "connected":
            pytest.fail("The isolated test API must connect to PostgreSQL.", pytrace=False)
        try:
            yield client, email, mailbox, captured
        finally:
            # Recheck both process and database identity before committing scoped cleanup.
            version = client.get("/api/v1/system/version")
            if version.status_code != 200 or version.json()["data"]["environment"] != "test":
                pytest.fail("The test API identity changed; cleanup was refused.", pytrace=False)
            identity = database_connection.execute(
                "SELECT current_database(), current_user, "
                "host(inet_server_addr()), inet_server_port()"
            ).fetchone()
            if identity != ("loanquality_test", "loanquality_test", "127.0.0.1", 55432):
                pytest.fail("The cleanup database identity changed.", pytrace=False)
            row = database_connection.execute(
                "SELECT id FROM users WHERE email = %s AND full_name = %s",
                (email, "Independent synthetic authentication fixture"),
            ).fetchone()
            if row is not None:
                user_id = row[0]
                delete_owned_loans(database_connection, [user_id])
                database_connection.execute(
                    "DELETE FROM notifications WHERE user_id = %s", (user_id,)
                )
                database_connection.execute(
                    "DELETE FROM account_tokens WHERE user_id = %s", (user_id,)
                )
                database_connection.execute(
                    "DELETE FROM refresh_tokens WHERE token_family_id IN "
                    "(SELECT id FROM session_families WHERE user_id = %s)",
                    (user_id,),
                )
                database_connection.execute(
                    "DELETE FROM session_families WHERE user_id = %s", (user_id,)
                )
                database_connection.execute("DELETE FROM user_roles WHERE user_id = %s", (user_id,))
                database_connection.execute(
                    "DELETE FROM audit_logs WHERE actor_id = %s OR target_id = %s",
                    (user_id, user_id),
                )
                deleted = database_connection.execute(
                    "DELETE FROM users WHERE id = %s AND email = %s", (user_id, email)
                ).rowcount
                assert deleted == 1
                database_connection.commit()
            # Isolate independent journeys on the shared loopback address, only
            # within the owned runner's ephemeral signing scope. A rate-limit
            # case still keeps every attempt made inside that case.
            if os.environ.get("QA_OWNS_TEST_AUTH_SCOPE") == "1":
                run_secret = os.environ.get("TEST_JWT_SECRET")
                if not run_secret or len(run_secret) < 43:
                    pytest.fail("The owned HTTP test scope is missing.", pytrace=False)
                for action in (
                    "login",
                    "register",
                    "verify_email",
                    "resend_verification",
                    "forgot_password",
                    "refresh",
                    "reset_password",
                ):
                    owned_bucket = hmac.new(
                        run_secret.encode(),
                        f"rate-limit\x00{action}:ip\x00127.0.0.1".encode(),
                        hashlib.sha256,
                    ).hexdigest()
                    database_connection.execute(
                        "DELETE FROM auth_rate_limits WHERE bucket_key = %s", (owned_bucket,)
                    )
                database_connection.commit()
            for path in mailbox.glob("*.eml"):
                message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
                if str(message["To"]) == email:
                    captured.add(path)
            for path in captured:
                if path.parent.resolve() == mailbox and path.suffix == ".eml":
                    path.unlink(missing_ok=True)


def mutation(client, method, path, payload=None):
    csrf = client.cookies.get("lqa_csrf")
    if csrf is None:
        response = client.get("/api/v1/auth/csrf")
        assert response.status_code == 200
        csrf = response.json()["data"]["csrf_token"]
    return client.request(
        method,
        path,
        json=payload if payload is not None else {},
        headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
    )


def delivered_token(mailbox, email, purpose, captured):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        for path in sorted(
            mailbox.glob("*.eml"), key=lambda item: item.stat().st_mtime_ns, reverse=True
        ):
            message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
            if str(message["To"]) != email:
                continue
            captured.add(path)
            body = message.get_body(preferencelist=("plain",))
            if body is None:
                continue
            lines = str(body.get_content()).splitlines()
            if f"Purpose: {purpose}" not in lines:
                continue
            for line in lines:
                if line.startswith("Token: "):
                    return line.removeprefix("Token: ").strip()
        time.sleep(0.05)
    pytest.fail("The synthetic test notification was not captured.", pytrace=False)


def assert_authentication_denied(response):
    assert response.status_code == 401
    assert set(response.json()) == {"error", "request_id"}
    assert set(response.json()["error"]) == {"code", "message"}


def assert_status(response, expected):
    # Keep request payload arguments out of pytest's rewritten assertion values.
    assert response.status_code == expected


@pytest.fixture
def isolated_auth_target(database_connection):
    with isolated_http_target(database_connection) as target:
        yield target
