"""Fail-closed connections for independent tests of the isolated PostgreSQL DB.

Each test owns a transaction that is rolled back. No fixture truncates a table,
changes a database owner, or connects to the development database.
"""

import os
from collections.abc import Iterator

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict

_ALLOWED_CONNECTION_KEYS = {"host", "port", "dbname", "user", "password"}


def guarded_connection(variable: str, expected_user: str) -> psycopg.Connection:
    """Validate both configured and live identity without displaying the DSN."""
    value = os.environ.get(variable)
    if not value:
        pytest.fail(
            f"{variable} is required for isolated database tests.", pytrace=False
        )
    try:
        parameters = conninfo_to_dict(value)
    except psycopg.ProgrammingError:
        pytest.fail(f"{variable} must be a PostgreSQL connection URL.", pytrace=False)
    if (
        set(parameters) - _ALLOWED_CONNECTION_KEYS
        or parameters.get("host") != "127.0.0.1"
        or parameters.get("port") != "55432"
        or parameters.get("dbname") != "loanquality_test"
        or parameters.get("user") != expected_user
        or not parameters.get("password")
    ):
        pytest.fail(
            f"{variable} does not identify the allowlisted test database/user.",
            pytrace=False,
        )
    connection = psycopg.connect(
        **parameters,
        hostaddr="127.0.0.1",
        connect_timeout=3,
        application_name="loanquality-qa-phase2",
        options="-c statement_timeout=3000 -c lock_timeout=2000",
    )
    try:
        identity = connection.execute(
            "SELECT current_database(), current_user, host(inet_server_addr()), inet_server_port()"
        ).fetchone()
        if identity != ("loanquality_test", expected_user, "127.0.0.1", 55432):
            pytest.fail(
                "Connected database identity does not match the isolated target.",
                pytrace=False,
            )
    except BaseException:
        connection.close()
        raise
    return connection


@pytest.fixture
def database_connection() -> Iterator[psycopg.Connection]:
    connection = guarded_connection("TEST_DATABASE_URL", "loanquality_test")
    try:
        yield connection
    finally:
        connection.rollback()
        connection.close()


@pytest.fixture
def runtime_connection() -> Iterator[psycopg.Connection]:
    connection = guarded_connection(
        "TEST_RUNTIME_DATABASE_URL", "loanquality_test_runtime"
    )
    try:
        yield connection
    finally:
        connection.rollback()
        connection.close()
