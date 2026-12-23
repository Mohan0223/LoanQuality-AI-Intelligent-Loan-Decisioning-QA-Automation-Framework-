"""Real PostgreSQL authentication tests, isolated by an outer rollback transaction.

HTTP requests may commit their own savepoints. No account, session, rate counter,
or audit event survives the fixture, and no development database is contacted.
"""

import os
import secrets
from collections.abc import AsyncIterator, Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email import policy
from email.parser import BytesParser
from hashlib import sha256
from pathlib import Path
from typing import cast
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
from argon2 import PasswordHasher
from cryptography.fernet import Fernet
from dotenv import dotenv_values
from pydantic import SecretStr
from sqlalchemy import select, update
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.auth_config import AuthSettings
from app.core.config import PROJECT_ROOT, Settings
from app.core.security import Security
from app.db.targets import assert_connection_target, load_target, target_engine
from app.main import create_app
from app.models import (
    AccountToken,
    AuthRateLimit,
    Notification,
    RefreshToken,
    Role,
    SessionFamily,
    User,
    UserRole,
)
from app.services.mailbox import FileMailbox, MailDispatcher

pytestmark = pytest.mark.anyio

ORIGIN = "http://127.0.0.1:5173"
PASSWORD = "Synthetic!Account-Only-83"
NEW_PASSWORD = "Synthetic!Replacement-Only-94"


@dataclass
class AuthAPI:
    client: httpx.AsyncClient
    sessions: sessionmaker[Session]
    mailbox: Path
    configuration: AuthSettings


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _runtime_url() -> SecretStr:
    values = dotenv_values(PROJECT_ROOT / ".env")
    raw = os.environ.get("TEST_RUNTIME_DATABASE_URL") or values.get("TEST_RUNTIME_DATABASE_URL")
    if not raw:
        pytest.fail("The isolated test runtime URL is required.", pytrace=False)
    parsed = make_url(raw)
    if (
        parsed.drivername not in {"postgresql", "postgresql+psycopg"}
        or parsed.host != "127.0.0.1"
        or parsed.port != 55432
        or parsed.database != "loanquality_test"
        or parsed.username != "loanquality_test_runtime"
        or not parsed.password
        or parsed.query
    ):
        pytest.fail("The runtime URL must identify the allowlisted test target.", pytrace=False)
    return SecretStr(parsed.set(drivername="postgresql+psycopg").render_as_string(False))


@pytest.fixture
def sessions() -> Iterator[sessionmaker[Session]]:
    target = load_target("test")
    engine = target_engine(target)
    try:
        with engine.connect() as connection:
            assert_connection_target(connection, target)
            connection.rollback()
            transaction = connection.begin()
            factory = sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            try:
                yield factory
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


@pytest.fixture
async def api(sessions: sessionmaker[Session], tmp_path: Path) -> AsyncIterator[AuthAPI]:
    configuration = AuthSettings(
        _env_file=None,
        app_env="test",
        jwt_secret=SecretStr(secrets.token_urlsafe(64)),
        mail_encryption_key=SecretStr(Fernet.generate_key().decode("ascii")),
        login_limit=50,
        ip_limit=200,
    )
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url=_runtime_url(),
        allowed_origins=[ORIGIN],
    )
    application = create_app(
        settings=settings,
        database_probe=lambda: True,
        session_factory=sessions,
        auth_settings=configuration,
        mailbox=FileMailbox(tmp_path),
    )
    async with (
        application.router.lifespan_context(application),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application),
            base_url="http://testserver",
        ) as client,
    ):
        await bootstrap(client)
        yield AuthAPI(client, sessions, tmp_path, configuration)


async def bootstrap(client: httpx.AsyncClient) -> str:
    response = await client.get("/api/v1/auth/csrf")
    assert response.status_code == 200
    token = cast(str, response.json()["data"]["csrf_token"])
    matches_cookie = token == client.cookies.get("lqa_csrf")
    assert matches_cookie
    return token


async def unsafe(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    payload: Mapping[str, object] | None = None,
) -> httpx.Response:
    token = client.cookies.get("lqa_csrf")
    if token is None:
        token = await bootstrap(client)
    return await client.request(
        method,
        path,
        json=payload if payload is not None else {},
        headers={"Origin": ORIGIN, "X-CSRF-Token": token},
    )


def registration(email: str | None = None) -> dict[str, object]:
    return {
        "full_name": "Synthetic authentication fixture",
        "email": email or f"auth.{uuid4().hex}@example.test",
        "password": PASSWORD,
        "confirm_password": PASSWORD,
        "accepted_privacy_terms": True,
    }


def mailbox_token(api: AuthAPI, email: str, purpose: str) -> str:
    for path in sorted(
        api.mailbox.glob("*.eml"), key=lambda item: item.stat().st_mtime_ns, reverse=True
    ):
        message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
        if str(message["To"]) != email:
            continue
        body = message.get_body(preferencelist=("plain",))
        if body is None:
            continue
        lines = str(body.get_content()).splitlines()
        if f"Purpose: {purpose}" in lines:
            for line in lines:
                if line.startswith("Token: "):
                    return line.removeprefix("Token: ").strip()
    pytest.fail("The synthetic account notification was not delivered.", pytrace=False)


def safe_error(response: httpx.Response, status: int, *private: str) -> None:
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"error", "request_id"}
    assert set(body["error"]) == {"code", "message"}
    assert body["request_id"] == response.headers["X-Request-ID"]
    private_was_redacted = all(value not in response.text for value in private)
    assert private_was_redacted
    assert "Traceback" not in response.text


async def registered(api: AuthAPI) -> tuple[str, str]:
    payload = registration()
    response = await unsafe(api.client, "POST", "/api/v1/auth/register", payload)
    assert response.status_code == 201
    email = cast(str, payload["email"])
    return email, mailbox_token(api, email, "VERIFY_EMAIL")


async def verified(api: AuthAPI) -> str:
    email, token = await registered(api)
    response = await unsafe(api.client, "POST", "/api/v1/auth/verify-email", {"token": token})
    assert response.status_code == 200
    return email


async def login(client: httpx.AsyncClient, email: str, password: str = PASSWORD) -> httpx.Response:
    return await unsafe(
        client, "POST", "/api/v1/auth/login", {"email": email, "password": password}
    )


def fixture_user(api: AuthAPI, role: str = "APPLICANT") -> tuple[UUID, str]:
    identifier = uuid4()
    email = f"auth.{identifier.hex}@example.test"
    with api.sessions() as session:
        role_id = session.scalar(select(Role.id).where(Role.code == role))
        assert role_id is not None
        session.add(
            User(
                id=identifier,
                email=email,
                full_name="Synthetic verified fixture",
                password_hash=PasswordHasher().hash(PASSWORD),
                is_active=True,
                email_verified=True,
            )
        )
        session.flush()
        session.add(UserRole(user_id=identifier, role_id=role_id))
        session.commit()
    return identifier, email


async def test_complete_account_lifecycle_and_cookie_contract(api: AuthAPI) -> None:
    email, token = await registered(api)
    safe_error(await login(api.client, email), 401, PASSWORD)
    response = await unsafe(api.client, "POST", "/api/v1/auth/verify-email", {"token": token})
    assert response.status_code == 200
    response = await login(api.client, email)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["user"]["email"] == email
    assert data["user"]["roles"] == ["APPLICANT"]
    assert "profile:manage_own" in data["user"]["permissions"]
    cookie_matches = data["csrf_token"] == api.client.cookies.get("lqa_csrf")
    assert cookie_matches
    headers = response.headers.get_list("set-cookie")
    for name, path in (("lqa_access", "/api/v1"), ("lqa_refresh", "/api/v1/auth")):
        protected = any(
            header.startswith(f"{name}=")
            and "httponly" in header.lower()
            and f"path={path};" in header.lower()
            and "samesite=lax" in header.lower()
            for header in headers
        )
        assert protected
    me = await api.client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["data"]["email"] == email
    old_refresh = api.client.cookies.get("lqa_refresh")
    refreshed = await unsafe(api.client, "POST", "/api/v1/auth/refresh")
    assert refreshed.status_code == 200
    rotated = old_refresh != api.client.cookies.get("lqa_refresh")
    assert rotated
    logout = await unsafe(api.client, "POST", "/api/v1/auth/logout")
    assert logout.status_code == 204
    assert logout.content == b""
    safe_error(await api.client.get("/api/v1/auth/me"), 401)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("full_name", " "),
        ("email", "invalid-address"),
        ("password", "short"),
        ("confirm_password", "does-not-match"),
        ("accepted_privacy_terms", False),
        ("roles", ["ADMINISTRATOR"]),
        ("is_active", True),
    ],
)
async def test_registration_validation_and_mass_assignment_are_safe(
    api: AuthAPI, field: str, value: object
) -> None:
    payload = registration()
    payload[field] = value
    response = await unsafe(api.client, "POST", "/api/v1/auth/register", payload)
    safe_error(response, 422, PASSWORD, str(payload["email"]))
    with api.sessions() as session:
        assert session.scalar(select(User.id).where(User.email == payload["email"])) is None


async def test_normalized_email_cannot_be_registered_twice(api: AuthAPI) -> None:
    email = f"auth.{uuid4().hex}@example.test"
    payload = registration(f"  {email.upper()}  ")
    assert (await unsafe(api.client, "POST", "/api/v1/auth/register", payload)).status_code == 201
    response = await unsafe(api.client, "POST", "/api/v1/auth/register", registration(email))
    safe_error(response, 409, PASSWORD)
    with api.sessions() as session:
        assert session.scalar(select(User.email).where(User.email == email)) == email


async def test_verification_token_is_single_use_and_purpose_bound(api: AuthAPI) -> None:
    email, token = await registered(api)
    response = await unsafe(
        api.client,
        "POST",
        "/api/v1/auth/reset-password",
        {"token": token, "new_password": NEW_PASSWORD, "new_password_confirmation": NEW_PASSWORD},
    )
    safe_error(response, 400, token, NEW_PASSWORD)
    assert (
        await unsafe(api.client, "POST", "/api/v1/auth/verify-email", {"token": token})
    ).status_code == 200
    safe_error(
        await unsafe(api.client, "POST", "/api/v1/auth/verify-email", {"token": token}),
        400,
        token,
    )
    with api.sessions() as session:
        user = session.scalar(select(User).where(User.email == email))
        assert user is not None and user.email_verified and user.is_active


async def test_expired_verification_does_not_verify_account(api: AuthAPI) -> None:
    email, token = await registered(api)
    now = datetime.now(UTC)
    with api.sessions() as session:
        session.execute(
            update(AccountToken)
            .where(AccountToken.token_hash == sha256(token.encode()).hexdigest())
            .values(created_at=now - timedelta(days=2), expires_at=now - timedelta(days=1))
        )
        session.commit()
    safe_error(
        await unsafe(api.client, "POST", "/api/v1/auth/verify-email", {"token": token}),
        400,
        token,
    )
    with api.sessions() as session:
        user = session.scalar(select(User).where(User.email == email))
        assert user is not None and not user.email_verified and user.is_active


async def test_generic_account_recovery_and_resend_replace_old_verification(api: AuthAPI) -> None:
    email, old_token = await registered(api)
    unknown = f"missing.{uuid4().hex}@example.test"
    for path in ("resend-verification", "forgot-password"):
        known_response = await unsafe(api.client, "POST", f"/api/v1/auth/{path}", {"email": email})
        unknown_response = await unsafe(
            api.client, "POST", f"/api/v1/auth/{path}", {"email": unknown}
        )
        assert known_response.status_code == unknown_response.status_code == 200
        assert known_response.json()["data"] == unknown_response.json()["data"]
        absent = all(
            value not in known_response.text + unknown_response.text for value in (email, unknown)
        )
        assert absent
    token = mailbox_token(api, email, "VERIFY_EMAIL")
    replaced = token != old_token
    assert replaced
    safe_error(
        await unsafe(api.client, "POST", "/api/v1/auth/verify-email", {"token": old_token}),
        400,
        old_token,
    )


async def test_reset_password_is_single_use_and_revokes_existing_session(api: AuthAPI) -> None:
    email = await verified(api)
    assert (await login(api.client, email)).status_code == 200
    assert (
        await unsafe(api.client, "POST", "/api/v1/auth/forgot-password", {"email": email})
    ).status_code == 200
    token = mailbox_token(api, email, "RESET_PASSWORD")
    safe_error(
        await unsafe(api.client, "POST", "/api/v1/auth/verify-email", {"token": token}),
        400,
        token,
    )
    payload = {
        "token": token,
        "new_password": NEW_PASSWORD,
        "new_password_confirmation": NEW_PASSWORD,
    }
    assert (
        await unsafe(api.client, "POST", "/api/v1/auth/reset-password", payload)
    ).status_code == 204
    safe_error(await api.client.get("/api/v1/auth/me"), 401)
    safe_error(await unsafe(api.client, "POST", "/api/v1/auth/reset-password", payload), 400, token)
    safe_error(await login(api.client, email), 401, PASSWORD)
    assert (await login(api.client, email, NEW_PASSWORD)).status_code == 200


async def test_password_change_requires_current_password_and_revokes_access(api: AuthAPI) -> None:
    _, email = fixture_user(api)
    assert (await login(api.client, email)).status_code == 200
    payload = {
        "current_password": "Synthetic!Wrong-Current-Password",
        "new_password": NEW_PASSWORD,
        "new_password_confirmation": NEW_PASSWORD,
    }
    safe_error(await unsafe(api.client, "PATCH", "/api/v1/auth/password", payload), 401)
    payload["current_password"] = PASSWORD
    assert (await unsafe(api.client, "PATCH", "/api/v1/auth/password", payload)).status_code == 204
    safe_error(await api.client.get("/api/v1/auth/me"), 401)
    safe_error(await login(api.client, email), 401, PASSWORD)
    assert (await login(api.client, email, NEW_PASSWORD)).status_code == 200


async def test_refresh_reuse_revokes_the_rotated_family_immediately(api: AuthAPI) -> None:
    _, email = fixture_user(api)
    assert (await login(api.client, email)).status_code == 200
    previous = api.client.cookies.get("lqa_refresh")
    assert previous is not None
    assert (await unsafe(api.client, "POST", "/api/v1/auth/refresh")).status_code == 200
    api.client.cookies.set("lqa_refresh", previous, domain="testserver.local", path="/api/v1/auth")
    safe_error(await unsafe(api.client, "POST", "/api/v1/auth/refresh"), 401, previous)
    safe_error(await api.client.get("/api/v1/auth/me"), 401)


async def test_logout_revokes_only_its_own_session_family(api: AuthAPI) -> None:
    _, email = fixture_user(api)
    assert (await login(api.client, email)).status_code == 200
    transport = api.client._transport
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as other:
        await bootstrap(other)
        assert (await login(other, email)).status_code == 200
        assert (await unsafe(api.client, "POST", "/api/v1/auth/logout")).status_code == 204
        safe_error(await api.client.get("/api/v1/auth/me"), 401)
        assert (await other.get("/api/v1/auth/me")).status_code == 200


@pytest.mark.parametrize("mode", ["signature", "expired"])
async def test_forged_or_expired_access_jwt_is_rejected(api: AuthAPI, mode: str) -> None:
    _, email = fixture_user(api)
    assert (await login(api.client, email)).status_code == 200
    original = api.client.cookies.get("lqa_access")
    assert original is not None
    claims = jwt.decode(original, options={"verify_signature": False})
    secret = api.configuration.jwt_secret.get_secret_value()
    if mode == "signature":
        secret = secrets.token_urlsafe(64)
    else:
        claims["iat"] = int((datetime.now(UTC) - timedelta(minutes=3)).timestamp())
        claims["nbf"] = claims["iat"]
        claims["exp"] = int((datetime.now(UTC) - timedelta(minutes=1)).timestamp())
    forged = jwt.encode(claims, secret, algorithm="HS256")
    api.client.cookies.set("lqa_access", forged, domain="testserver.local", path="/api/v1")
    safe_error(await api.client.get("/api/v1/auth/me"), 401, forged)


@pytest.mark.parametrize(
    "fault", ["missing_origin", "foreign_origin", "missing_header", "mismatch"]
)
async def test_unsafe_request_requires_origin_and_matching_csrf(api: AuthAPI, fault: str) -> None:
    token = api.client.cookies.get("lqa_csrf")
    assert token is not None
    headers = {"Origin": ORIGIN, "X-CSRF-Token": token}
    if fault == "missing_origin":
        headers.pop("Origin")
    elif fault == "foreign_origin":
        headers["Origin"] = "https://foreign.example.test"
    elif fault == "missing_header":
        headers.pop("X-CSRF-Token")
    else:
        headers["X-CSRF-Token"] = secrets.token_urlsafe(32)
    safe_error(
        await api.client.post("/api/v1/auth/register", json=registration(), headers=headers),
        403,
        token,
    )


async def test_csrf_from_another_authenticated_session_is_rejected(api: AuthAPI) -> None:
    _, email = fixture_user(api)
    assert (await login(api.client, email)).status_code == 200
    own_token = api.client.cookies.get("lqa_csrf")
    assert own_token is not None
    async with httpx.AsyncClient(
        transport=api.client._transport, base_url="http://testserver"
    ) as other:
        await bootstrap(other)
        assert (await login(other, email)).status_code == 200
        foreign_token = other.cookies.get("lqa_csrf")
        assert foreign_token is not None
        api.client.cookies.set("lqa_csrf", foreign_token, domain="testserver.local", path="/api/v1")
        response = await api.client.post(
            "/api/v1/auth/refresh",
            json={},
            headers={"Origin": ORIGIN, "X-CSRF-Token": foreign_token},
        )
    safe_error(response, 403, own_token, foreign_token)


async def test_owner_scope_and_profile_mass_assignment_are_enforced(api: AuthAPI) -> None:
    own_id, email = fixture_user(api)
    other_id, _ = fixture_user(api)
    assert (await login(api.client, email)).status_code == 200
    assert (await api.client.get(f"/api/v1/users/{own_id}")).status_code == 200
    safe_error(await api.client.get(f"/api/v1/users/{other_id}"), 404)
    safe_error(
        await unsafe(api.client, "PATCH", f"/api/v1/users/{other_id}", {"full_name": "Other"}),
        404,
    )
    response = await unsafe(
        api.client,
        "PATCH",
        f"/api/v1/users/{own_id}",
        {"full_name": "Renamed synthetic fixture"},
    )
    assert response.status_code == 200
    assert response.json()["data"]["full_name"] == "Renamed synthetic fixture"
    for payload in ({"roles": ["ADMINISTRATOR"]}, {"is_active": True}, {"email_verified": True}):
        safe_error(
            await unsafe(api.client, "PATCH", f"/api/v1/users/{own_id}", payload),
            422,
        )


async def test_qa_role_does_not_gain_administrator_authority(api: AuthAPI) -> None:
    _, email = fixture_user(api, "QA_ENGINEER")
    target_id, _ = fixture_user(api)
    assert (await login(api.client, email)).status_code == 200
    safe_error(await api.client.get("/api/v1/users"), 403)
    safe_error(await api.client.get(f"/api/v1/users/{target_id}"), 404)
    safe_error(
        await unsafe(
            api.client, "PATCH", f"/api/v1/users/{target_id}/status", {"is_active": False}
        ),
        403,
    )
    safe_error(
        await unsafe(
            api.client, "PUT", f"/api/v1/users/{target_id}/roles", {"roles": ["ADMINISTRATOR"]}
        ),
        403,
    )


async def test_administrator_can_list_and_disable_users(api: AuthAPI) -> None:
    _, administrator_email = fixture_user(api, "ADMINISTRATOR")
    target_id, target_email = fixture_user(api)
    assert (await login(api.client, target_email)).status_code == 200
    async with httpx.AsyncClient(
        transport=api.client._transport, base_url="http://testserver"
    ) as administrator:
        await bootstrap(administrator)
        assert (await login(administrator, administrator_email)).status_code == 200
        listed = await administrator.get("/api/v1/users", params={"page": 1, "page_size": 10})
        assert listed.status_code == 200
        assert (await administrator.get(f"/api/v1/users/{target_id}")).status_code == 200
        disabled = await unsafe(
            administrator, "PATCH", f"/api/v1/users/{target_id}/status", {"is_active": False}
        )
        assert disabled.status_code == 200
    safe_error(await api.client.get("/api/v1/auth/me"), 401)
    safe_error(await login(api.client, target_email), 401, PASSWORD)


async def test_role_change_revokes_existing_access_and_applies_on_next_login(api: AuthAPI) -> None:
    _, administrator_email = fixture_user(api, "ADMINISTRATOR")
    target_id, target_email = fixture_user(api)
    assert (await login(api.client, target_email)).status_code == 200
    async with httpx.AsyncClient(
        transport=api.client._transport, base_url="http://testserver"
    ) as administrator:
        await bootstrap(administrator)
        assert (await login(administrator, administrator_email)).status_code == 200
        response = await unsafe(
            administrator, "PUT", f"/api/v1/users/{target_id}/roles", {"roles": ["QA_ENGINEER"]}
        )
        assert response.status_code == 200
    safe_error(await api.client.get("/api/v1/auth/me"), 401)
    response = await login(api.client, target_email)
    assert response.status_code == 200
    assert response.json()["data"]["user"]["roles"] == ["QA_ENGINEER"]
    assert "user:manage" not in response.json()["data"]["user"]["permissions"]


async def test_persistence_contains_digests_and_redacted_delivered_outbox(api: AuthAPI) -> None:
    email, token = await registered(api)
    with api.sessions() as session:
        user = session.scalar(select(User).where(User.email == email))
        assert user is not None
        assert user.password_hash.startswith("$argon2id$")
        account = session.scalar(select(AccountToken).where(AccountToken.user_id == user.id))
        assert account is not None
        digest_matches = account.token_hash == sha256(token.encode()).hexdigest()
        assert digest_matches
        notification = session.scalar(select(Notification).where(Notification.user_id == user.id))
        assert notification is not None and notification.status == "SENT"
        assert notification.payload_encrypted is None
        assert notification.sent_at is not None
    assert (
        await unsafe(api.client, "POST", "/api/v1/auth/verify-email", {"token": token})
    ).status_code == 200
    assert (await login(api.client, email)).status_code == 200
    refresh = api.client.cookies.get("lqa_refresh")
    assert refresh is not None
    with api.sessions() as session:
        hashes = session.scalars(select(RefreshToken.token_hash)).all()
        digest_is_persisted = sha256(refresh.encode()).hexdigest() in hashes
        plaintext_is_absent = refresh not in hashes
        assert digest_is_persisted and plaintext_is_absent


async def test_login_rate_limit_returns_safe_429(api: AuthAPI) -> None:
    _, email = fixture_user(api)
    limited = api.configuration.model_copy(update={"login_limit": 2})
    application = create_app(
        settings=Settings(_env_file=None, app_env="test", database_url=_runtime_url()),
        database_probe=lambda: True,
        session_factory=api.sessions,
        auth_settings=limited,
        mailbox=FileMailbox(api.mailbox),
    )
    async with (
        application.router.lifespan_context(application),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application), base_url="http://testserver"
        ) as client,
    ):
        await bootstrap(client)
        for _ in range(2):
            safe_error(await login(client, email, "Synthetic!Wrong-Password-83"), 401)
        response = await login(client, email, "Synthetic!Wrong-Password-83")
        safe_error(response, 429, email)
        assert int(response.headers["Retry-After"]) >= 1


class UnavailableMailbox(FileMailbox):
    def deliver(
        self,
        notification_id: UUID,
        recipient: str,
        template: str,
        payload: dict[str, str],
    ) -> Path:
        raise OSError("Synthetic local provider failure.")


async def pending_notification(api: AuthAPI) -> tuple[UUID, str]:
    application = create_app(
        settings=Settings(_env_file=None, app_env="test", database_url=_runtime_url()),
        database_probe=lambda: True,
        session_factory=api.sessions,
        auth_settings=api.configuration,
        mailbox=UnavailableMailbox(api.mailbox),
    )
    email = f"mail.{uuid4().hex}@example.test"
    async with (
        application.router.lifespan_context(application),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application), base_url="http://testserver"
        ) as client,
    ):
        await bootstrap(client)
        response = await unsafe(client, "POST", "/api/v1/auth/register", registration(email))
        assert response.status_code == 201
    with api.sessions() as session:
        identifier = session.scalar(select(Notification.id).where(Notification.recipient == email))
        assert identifier is not None
    return identifier, email


async def test_mail_failure_preserves_account_and_retry_is_idempotent(api: AuthAPI) -> None:
    identifier, email = await pending_notification(api)
    with api.sessions() as session:
        notification = session.get(Notification, identifier)
        assert notification is not None and notification.status == "PENDING"
        assert notification.attempts == 1
        assert notification.last_error_code == "DELIVERY_FAILED"
        assert notification.payload_encrypted is not None
        user = session.scalar(select(User).where(User.email == email))
        assert user is not None
        assert session.scalar(select(AccountToken.id).where(AccountToken.user_id == user.id))
    dispatcher = MailDispatcher(api.sessions, api.configuration, FileMailbox(api.mailbox))
    assert dispatcher.send(identifier, force=True)
    assert not dispatcher.send(identifier, force=True)
    assert len(list(api.mailbox.glob("*.eml"))) == 1
    with api.sessions() as session:
        notification = session.get(Notification, identifier)
        assert notification is not None and notification.status == "SENT"
        assert notification.attempts == 2
        assert notification.payload_encrypted is None
        assert notification.sent_at is not None
    token = mailbox_token(api, email, "VERIFY_EMAIL")
    assert (
        await unsafe(api.client, "POST", "/api/v1/auth/verify-email", {"token": token})
    ).status_code == 200


async def test_expired_mail_payload_is_discarded_without_delivery(api: AuthAPI) -> None:
    identifier, _ = await pending_notification(api)
    security = Security(api.configuration)
    with api.sessions() as session:
        notification = session.get(Notification, identifier)
        assert notification is not None and notification.payload_encrypted is not None
        payload = security.decrypt_payload(notification.payload_encrypted)
        payload["expires_at"] = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
        notification.payload_encrypted = security.encrypt_payload(payload)
        session.commit()
    dispatcher = MailDispatcher(api.sessions, api.configuration, FileMailbox(api.mailbox))
    assert not dispatcher.send(identifier, force=True)
    assert not list(api.mailbox.glob("*.eml"))
    with api.sessions() as session:
        notification = session.get(Notification, identifier)
        assert notification is not None and notification.status == "FAILED"
        assert notification.last_error_code == "TOKEN_EXPIRED"
        assert notification.payload_encrypted is None


async def test_mail_dispatcher_does_not_take_a_live_lease(api: AuthAPI) -> None:
    identifier, _ = await pending_notification(api)
    with api.sessions() as session:
        notification = session.get(Notification, identifier)
        assert notification is not None
        notification.status = "SENDING"
        notification.claim_id = uuid4()
        notification.lease_until = datetime.now(UTC) + timedelta(minutes=1)
        session.commit()
    dispatcher = MailDispatcher(api.sessions, api.configuration, FileMailbox(api.mailbox))
    assert not dispatcher.send(identifier, force=True)
    assert not list(api.mailbox.glob("*.eml"))
    with api.sessions() as session:
        notification = session.get(Notification, identifier)
        assert notification is not None and notification.status == "SENDING"
        assert notification.attempts == 1


async def test_mail_retry_recovers_expired_lease_after_file_was_written(api: AuthAPI) -> None:
    identifier, email = await pending_notification(api)
    mailbox = FileMailbox(api.mailbox)
    with api.sessions() as session:
        notification = session.get(Notification, identifier)
        assert notification is not None and notification.payload_encrypted is not None
        payload = Security(api.configuration).decrypt_payload(notification.payload_encrypted)
        notification.status = "SENDING"
        notification.claim_id = uuid4()
        notification.lease_until = datetime.now(UTC) - timedelta(seconds=1)
        session.commit()
    path = mailbox.deliver(identifier, email, "VERIFY_EMAIL", payload)
    modified_at = path.stat().st_mtime_ns
    dispatcher = MailDispatcher(api.sessions, api.configuration, mailbox)
    assert dispatcher.send(identifier, force=True)
    assert len(list(api.mailbox.glob("*.eml"))) == 1
    assert path.stat().st_mtime_ns == modified_at
    with api.sessions() as session:
        notification = session.get(Notification, identifier)
        assert notification is not None and notification.status == "SENT"
        assert notification.payload_encrypted is None


async def test_logout_with_expired_access_revokes_refresh_family(api: AuthAPI) -> None:
    _, email = fixture_user(api)
    assert (await login(api.client, email)).status_code == 200
    access = api.client.cookies.get("lqa_access")
    refresh = api.client.cookies.get("lqa_refresh")
    assert access is not None and refresh is not None
    claims = jwt.decode(access, options={"verify_signature": False})
    claims["iat"] = int((datetime.now(UTC) - timedelta(minutes=3)).timestamp())
    claims["nbf"] = claims["iat"]
    claims["exp"] = int((datetime.now(UTC) - timedelta(minutes=1)).timestamp())
    expired = jwt.encode(claims, api.configuration.jwt_secret.get_secret_value(), algorithm="HS256")
    api.client.cookies.set("lqa_access", expired, domain="testserver.local", path="/api/v1")
    assert (await unsafe(api.client, "POST", "/api/v1/auth/logout")).status_code == 204
    api.client.cookies.set("lqa_refresh", refresh, domain="testserver.local", path="/api/v1/auth")
    safe_error(await unsafe(api.client, "POST", "/api/v1/auth/refresh"), 401, refresh)


async def test_missing_session_csrf_requires_relogin_without_mutating_family(api: AuthAPI) -> None:
    identifier, email = fixture_user(api)
    assert (await login(api.client, email)).status_code == 200
    access = api.client.cookies.get("lqa_access")
    assert access is not None
    family_id = UUID(jwt.decode(access, options={"verify_signature": False})["sid"])
    with api.sessions() as session:
        family = session.get(SessionFamily, family_id)
        assert family is not None
        previous_digest = family.csrf_token_hash
    api.client.cookies.delete("lqa_csrf", domain="testserver.local", path="/api/v1")
    response = await api.client.get("/api/v1/auth/csrf")
    assert response.status_code == 200
    assert response.json()["data"]["requires_reauthentication"] is True
    with api.sessions() as session:
        family = session.get(SessionFamily, family_id)
        assert family is not None
        digest_unchanged = family.csrf_token_hash == previous_digest
        assert digest_unchanged
        assert family.revoked_at is None
    safe_error(
        await unsafe(
            api.client, "PATCH", f"/api/v1/users/{identifier}", {"full_name": "Unapplied name"}
        ),
        403,
    )
    assert (await login(api.client, email)).status_code == 200
    assert (await api.client.get("/api/v1/auth/me")).status_code == 200


async def test_name_email_normalization_preserves_password_whitespace(api: AuthAPI) -> None:
    email = f"auth.{uuid4().hex}@example.test"
    password = "  Synthetic!Whitespace-Preserved-83  "
    payload = registration(f"  {email.upper()}  ")
    payload.update(
        full_name="  Synthetic surrounding whitespace  ",
        password=password,
        confirm_password=password,
    )
    assert (await unsafe(api.client, "POST", "/api/v1/auth/register", payload)).status_code == 201
    token = mailbox_token(api, email, "VERIFY_EMAIL")
    assert (
        await unsafe(api.client, "POST", "/api/v1/auth/verify-email", {"token": token})
    ).status_code == 200
    safe_error(await login(api.client, email, password.strip()), 401, password)
    response = await login(api.client, f"  {email.upper()}  ", password)
    assert response.status_code == 200
    assert response.json()["data"]["user"]["email"] == email
    assert response.json()["data"]["user"]["full_name"] == "Synthetic surrounding whitespace"


async def test_anonymous_refresh_does_not_create_a_shared_empty_credential_bucket(
    api: AuthAPI,
) -> None:
    for _ in range(6):
        safe_error(await unsafe(api.client, "POST", "/api/v1/auth/refresh"), 401)
    security = Security(api.configuration)
    key = security.rate_bucket("refresh:identity", security.digest(""))
    with api.sessions() as session:
        assert session.get(AuthRateLimit, key) is None
