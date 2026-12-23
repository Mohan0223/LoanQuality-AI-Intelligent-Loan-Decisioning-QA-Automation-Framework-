"""Verify service semantics without substituting a fake for PostgreSQL integration."""

import io
import logging
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

import httpx
import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr, ValidationError

from app.core.auth_config import AuthSettings
from app.core.config import Settings
from app.core.logging import RedactedJsonFormatter
from app.main import DatabaseProbe, create_app

pytestmark = [pytest.mark.smoke, pytest.mark.anyio]


@pytest.fixture
def anyio_backend() -> str:
    """Run async tests on the standard library loop without requiring Trio."""
    return "asyncio"


@asynccontextmanager
async def api_client(settings: Settings, probe: DatabaseProbe) -> AsyncIterator[httpx.AsyncClient]:
    """Exercise ASGI and lifespan directly, independent of TestClient adapters."""
    application = create_app(
        settings,
        probe,
        auth_settings=AuthSettings(
            _env_file=None,
            app_env="test",
            jwt_secret=SecretStr(secrets.token_urlsafe(64)),
            mail_encryption_key=SecretStr(Fernet.generate_key().decode("ascii")),
        ),
    )
    async with (
        application.router.lifespan_context(application),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application),
            base_url="http://testserver",
        ) as client,
    ):
        yield client


@pytest.fixture
def settings() -> Settings:
    """Use a synthetic unused connection URL; injected probes perform no network IO."""
    return Settings(
        _env_file=None,
        app_name="LoanQuality AI",
        app_version="0.1.0",
        app_env="test",
        allowed_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        database_url=SecretStr(
            "postgresql+psycopg://unit_test:synthetic-test-password@127.0.0.1:1/unit_test"
        ),
    )


async def test_liveness_does_not_probe_an_unavailable_database(settings: Settings) -> None:
    def unavailable_database() -> bool:
        pytest.fail("Liveness must not depend on a database probe.")

    async with api_client(settings, unavailable_database) as client:
        response = await client.get("/health/live")

    assert response.status_code == 200
    assert response.json()["data"] == {"status": "alive"}
    assert str(UUID(response.headers["X-Request-ID"])) == response.json()["request_id"]


@pytest.mark.parametrize("database_ready", [True, False])
async def test_readiness_reflects_database_connectivity(
    settings: Settings, database_ready: bool
) -> None:
    async with api_client(settings, lambda: database_ready) as client:
        response = await client.get("/health/ready", headers={"X-Request-ID": "smoke-ready-001"})

    assert response.headers["X-Request-ID"] == "smoke-ready-001"
    assert response.json()["request_id"] == "smoke-ready-001"
    if database_ready:
        assert response.status_code == 200
        assert response.json()["data"] == {"status": "ready", "database": "connected"}
    else:
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"
        assert "data" not in response.json()


async def test_readiness_sanitizes_unexpected_probe_failures_and_logs(settings: Settings) -> None:
    private_failure = "synthetic-private-provider-failure"

    def failing_database() -> bool:
        raise RuntimeError(private_failure)

    async with api_client(settings, failing_database) as client:
        captured_logs = io.StringIO()
        handler = logging.StreamHandler(captured_logs)
        handler.setFormatter(RedactedJsonFormatter())
        logger = logging.getLogger("loanquality")
        logger.addHandler(handler)
        try:
            response = await client.get("/health/ready?secret=must-not-be-logged")
        finally:
            logger.removeHandler(handler)

    assert response.status_code == 503
    assert response.json()["error"] == {
        "code": "DATABASE_UNAVAILABLE",
        "message": "A required service is unavailable.",
    }
    assert private_failure not in response.text + captured_logs.getvalue()
    assert "must-not-be-logged" not in captured_logs.getvalue()
    assert "Traceback" not in response.text + captured_logs.getvalue()


@pytest.mark.parametrize("origin", ["http://127.0.0.1:5173", "http://localhost:5173"])
async def test_cors_supports_only_the_declared_frontend_origins(
    settings: Settings, origin: str
) -> None:
    async with api_client(settings, lambda: True) as client:
        response = await client.get("/health/ready", headers={"Origin": origin})

    assert response.headers["Access-Control-Allow-Origin"] == origin
    assert response.headers["Access-Control-Allow-Credentials"] == "true"
    assert "X-Request-ID" in response.headers["Access-Control-Expose-Headers"]
    assert "Retry-After" in response.headers["Access-Control-Expose-Headers"]


async def test_cors_does_not_allow_an_untrusted_origin(settings: Settings) -> None:
    async with api_client(settings, lambda: True) as client:
        response = await client.get("/health/live", headers={"Origin": "https://untrusted.example"})

    assert "Access-Control-Allow-Origin" not in response.headers


async def test_invalid_request_id_is_replaced(settings: Settings) -> None:
    async with api_client(settings, lambda: True) as client:
        response = await client.get(
            "/health/live", headers={"X-Request-ID": "invalid request id <>"}
        )

    generated_id = response.headers["X-Request-ID"]
    assert str(UUID(generated_id)) == generated_id
    assert response.json()["request_id"] == generated_id


async def test_version_exposes_only_minimal_local_metadata(settings: Settings) -> None:
    async with api_client(settings, lambda: True) as client:
        response = await client.get("/api/v1/system/version")

    assert response.status_code == 200
    assert response.json()["data"] == {
        "app_name": "LoanQuality AI",
        "version": "0.1.0",
        "environment": "test",
    }
    assert "synthetic-test-password" not in response.text
    assert "database_url" not in response.text.lower()


@pytest.mark.parametrize("connection_url", ["sqlite:///private.db", "invalid-private-connection"])
def test_configuration_rejects_other_drivers_without_exposing_input(connection_url: str) -> None:
    with pytest.raises(ValidationError) as failure:
        Settings(_env_file=None, database_url=SecretStr(connection_url), app_env="test")

    assert connection_url not in str(failure.value)
    assert "DATABASE_URL" in str(failure.value)


def test_configuration_requires_a_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValidationError) as failure:
        Settings(_env_file=None)

    assert "database_url" in str(failure.value)


@pytest.mark.parametrize("origin", ["*", "https://user:private@example.test/path"])
def test_configuration_rejects_unsafe_cors_origins(settings: Settings, origin: str) -> None:
    with pytest.raises(ValidationError) as failure:
        Settings(_env_file=None, database_url=settings.database_url, allowed_origins=[origin])

    assert "ALLOWED_ORIGINS" in str(failure.value)
    assert origin not in str(failure.value)
