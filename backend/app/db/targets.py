"""Explicit, credential-safe local database targets for migration and seed tools."""

import os
from dataclasses import dataclass
from typing import Literal

from dotenv import dotenv_values
from pydantic import SecretStr
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.pool import NullPool

from app.core.config import PROJECT_ROOT

Environment = Literal["development", "test", "production"]


@dataclass(frozen=True)
class DatabaseTarget:
    """Keep migration credentials out of reprs, logs and CLI arguments."""

    environment: Environment
    url: SecretStr
    database: str
    owner_role: str
    runtime_role: str


def load_target(environment: str) -> DatabaseTarget:
    """Load a guarded local target or an explicitly configured production target."""
    if environment not in {"development", "test", "production"}:
        raise ValueError("Choose an explicit environment: development, test, or production.")
    if environment == "production":
        values = dotenv_values(PROJECT_ROOT / ".env")
        raw = (
            os.environ.get("MIGRATION_DATABASE_URL")
            or os.environ.get("DATABASE_URL")
            or values.get("MIGRATION_DATABASE_URL")
            or values.get("DATABASE_URL")
        )
        try:
            url = make_url(raw or "")
            valid = url.drivername == "postgresql+psycopg" and bool(
                url.host and url.database and url.username and url.password
            )
        except (ArgumentError, ValueError, TypeError):
            valid = False
        if not valid:
            raise ValueError("Production migration database URL is invalid or missing.")
        return DatabaseTarget(
            environment="production",
            url=SecretStr(url.render_as_string(hide_password=False)),
            database=url.database or "",
            owner_role=url.username or "",
            runtime_role=url.username or "",
        )
    key, database, owner, runtime = (
        ("MIGRATION_DATABASE_URL", "loanquality_dev", "loanquality_migrator", "loanquality_app")
        if environment == "development"
        else (
            "TEST_DATABASE_URL",
            "loanquality_test",
            "loanquality_test",
            "loanquality_test_runtime",
        )
    )
    values = dotenv_values(PROJECT_ROOT / ".env")
    raw = os.environ.get(key) or values.get(key)
    try:
        url = make_url(raw or "")
        valid = (
            url.drivername in {"postgresql", "postgresql+psycopg"}
            and url.host == "127.0.0.1"
            and url.port == 55432
            and url.database == database
            and url.username == owner
            and bool(url.password)
            and not url.query
        )
    except (ArgumentError, ValueError, TypeError):
        valid = False
    if not valid:
        raise ValueError(f"{key} must identify the generated project-local maintenance database.")
    return DatabaseTarget(
        environment="development" if environment == "development" else "test",
        url=SecretStr(
            url.set(drivername="postgresql+psycopg").render_as_string(hide_password=False)
        ),
        database=database,
        owner_role=owner,
        runtime_role=runtime,
    )


def target_engine(target: DatabaseTarget) -> Engine:
    """One maintenance connection, finite SQL waits, no ambient host routing."""
    connect_args: dict[str, str | int] = {
        "connect_timeout": 3,
        "options": "-c statement_timeout=60000 -c lock_timeout=5000 -c search_path=public",
    }
    if target.environment != "production":
        connect_args["hostaddr"] = "127.0.0.1"
    return create_engine(
        target.url.get_secret_value(),
        poolclass=NullPool,
        connect_args=connect_args,
        echo=False,
        hide_parameters=True,
    )


def assert_connection_target(connection: Connection, target: DatabaseTarget) -> None:
    """Validate server identity before migration/seed writes are attempted."""
    observed = connection.execute(
        text(
            "SELECT current_database(), current_user, host(inet_server_addr()), inet_server_port()"
        )
    ).one()
    if target.environment == "production":
        if tuple(observed[:2]) != (target.database, target.owner_role):
            raise ValueError(
                "Connected production database identity does not match the selected target."
            )
        return
    if tuple(observed) != (target.database, target.owner_role, "127.0.0.1", 55432):
        raise ValueError("Connected database identity does not match the selected local target.")
