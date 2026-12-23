"""Create a private project-only PostgreSQL cluster and generated local settings.

Run with the backend virtual environment after installing its locked dependencies.
Existing credentials and data are reused; this script never deletes a cluster.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import subprocess
from pathlib import Path
from urllib.parse import quote

import psycopg
from dotenv import dotenv_values
from psycopg import sql
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".local"
PORT = 55432
URL_TARGETS = (
    ("DATABASE_URL", "loanquality_app", "loanquality_dev", "app", "postgresql+psycopg"),
    ("TEST_DATABASE_URL", "loanquality_test", "loanquality_test", "test", "postgresql"),
    (
        "MIGRATION_DATABASE_URL",
        "loanquality_migrator",
        "loanquality_dev",
        "migrator",
        "postgresql+psycopg",
    ),
    (
        "TEST_RUNTIME_DATABASE_URL",
        "loanquality_test_runtime",
        "loanquality_test",
        "test_runtime",
        "postgresql",
    ),
)


def run_binary(binary: Path, arguments: list[str]) -> None:
    # A daemon must not inherit a pipe whose EOF the caller is waiting for.
    control_log = LOCAL / "postgres-control.log"
    with control_log.open("a", encoding="utf-8") as output:
        result = subprocess.run(
            [str(binary), *arguments],
            check=False,
            stdout=output,
            stderr=subprocess.STDOUT,
            timeout=45,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    if result.returncode:
        raise RuntimeError(f"{binary.name} failed; inspect .local/postgres-control.log.")


def prepare_settings() -> dict[str, str]:
    LOCAL.mkdir(exist_ok=True)
    credential_path = LOCAL / "postgres-credentials.json"
    env_path = ROOT / ".env"
    if credential_path.exists():
        credentials = json.loads(credential_path.read_text(encoding="utf-8"))
    else:
        if env_path.exists():
            raise RuntimeError(
                "Existing .env found without local cluster credentials. Preserve it and configure PostgreSQL manually."
            )
        credentials = {
            "owner": secrets.token_urlsafe(32),
            "app": secrets.token_urlsafe(32),
            "test": secrets.token_urlsafe(32),
        }
    for key in ("migrator", "test_runtime"):
        if key not in credentials:
            credentials[key] = secrets.token_urlsafe(32)
    serialized = json.dumps(credentials)
    if not credential_path.exists() or credential_path.read_text(encoding="utf-8") != serialized:
        temporary = credential_path.with_suffix(".tmp")
        temporary.write_text(serialized, encoding="utf-8")
        temporary.replace(credential_path)
    if not env_path.exists():
        env_path.write_text(
            "APP_NAME=LoanQuality AI\nAPP_VERSION=0.1.0\nAPP_ENV=development\n"
            f"DATABASE_URL=postgresql+psycopg://loanquality_app:{quote(credentials['app'], safe='')}@127.0.0.1:{PORT}/loanquality_dev\n"
            f"TEST_DATABASE_URL=postgresql://loanquality_test:{quote(credentials['test'], safe='')}@127.0.0.1:{PORT}/loanquality_test\n"
            'ALLOWED_ORIGINS=["http://127.0.0.1:5173","http://localhost:5173"]\n',
            encoding="utf-8",
        )
    values = dotenv_values(env_path)
    missing = []
    for name, role, database, key, driver in URL_TARGETS[2:]:
        if name not in values:
            missing.append(
                f"{name}={driver}://{role}:{quote(credentials[key], safe='')}@127.0.0.1:{PORT}/{database}\n"
            )
    if missing:
        with env_path.open("a", encoding="utf-8") as stream:
            stream.write(
                "\n# Phase 2 maintenance and isolated runtime targets\n" + "".join(missing)
            )
    return credentials


def validate_local_settings(credentials: dict[str, str]) -> None:
    """Reject misdirected settings without exposing their secret URL values."""
    values = dotenv_values(ROOT / ".env")
    for name, role, database, key, driver in URL_TARGETS:
        try:
            url = make_url(os.environ.get(name) or values.get(name) or "")
            valid = (
                url.drivername == driver
                and url.host == "127.0.0.1"
                and url.port == PORT
                and url.username == role
                and url.database == database
                and url.password == credentials[key]
                and not url.query
            )
        except (ArgumentError, ValueError, TypeError):
            valid = False
        if not valid:
            raise RuntimeError(
                f"{name} must match this project's generated local database configuration; no settings changed."
            )


def configure_cluster(cluster: Path) -> None:
    """Reconcile managed settings even after initialization was interrupted."""
    managed_name = "loanquality-local.conf"
    managed = cluster / managed_name
    desired = (
        "# Managed by scripts/bootstrap_local.py; local development only.\n"
        "listen_addresses = '127.0.0.1'\nport = 55432\n"
        "shared_buffers = '32MB'\nmax_connections = 20\n"
        "work_mem = '2MB'\nmaintenance_work_mem = '16MB'\n"
        "password_encryption = 'scram-sha-256'\n"
    )
    if not managed.exists() or managed.read_text(encoding="utf-8") != desired:
        temporary = managed.with_suffix(".tmp")
        temporary.write_text(desired, encoding="utf-8")
        temporary.replace(managed)
    config = cluster / "postgresql.conf"
    include = f"include = '{managed_name}'"
    if include not in config.read_text(encoding="utf-8"):
        with config.open("a", encoding="utf-8") as stream:
            stream.write(
                "\n# Project-local settings, preserved across setup retries.\n" + include + "\n"
            )


def bootstrap(postgres_bin: Path) -> None:
    from auth_secrets import prepare_auth_secrets

    for name in ("initdb.exe", "pg_ctl.exe"):
        if not (postgres_bin / name).is_file():
            raise RuntimeError(f"Missing PostgreSQL tool: {name}")
    credentials = prepare_settings()
    validate_local_settings(credentials)
    prepare_auth_secrets(ROOT)
    cluster = LOCAL / "postgres-data"
    if not (cluster / "PG_VERSION").exists():
        if cluster.exists() and any(cluster.iterdir()):
            raise RuntimeError(
                "Incomplete nonempty cluster directory found; inspect it before retrying. No data removed."
            )
        password_path = LOCAL / "initdb-password.tmp"
        password_path.write_text(credentials["owner"] + "\n", encoding="utf-8")
        try:
            run_binary(
                postgres_bin / "initdb.exe",
                [
                    "-D",
                    str(cluster),
                    "--username=loanquality_owner",
                    "--auth=scram-sha-256",
                    "--encoding=UTF8",
                    "--locale=C",
                    "--pwfile",
                    str(password_path),
                ],
            )
        finally:
            password_path.unlink(missing_ok=True)
    configure_cluster(cluster)
    status = subprocess.run(
        [str(postgres_bin / "pg_ctl.exe"), "status", "-D", str(cluster)],
        check=False,
        capture_output=True,
        timeout=10,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    if status.returncode:
        run_binary(
            postgres_bin / "pg_ctl.exe",
            [
                "start",
                "-D",
                str(cluster),
                "-l",
                str(LOCAL / "postgres.log"),
                "-w",
                "-t",
                "20",
            ],
        )
    with psycopg.connect(
        host="127.0.0.1",
        hostaddr="127.0.0.1",
        port=PORT,
        user="loanquality_owner",
        password=credentials["owner"],
        dbname="postgres",
        connect_timeout=3,
        autocommit=True,
    ) as connection:
        actual_cluster = connection.execute("SHOW data_directory").fetchone()
        if actual_cluster is None or Path(actual_cluster[0]).resolve() != cluster.resolve():
            raise RuntimeError(
                "Port 55432 does not belong to this project's cluster; no roles or databases changed."
            )
        for _, role, _, key, _ in URL_TARGETS:
            if not connection.execute(
                "SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)
            ).fetchone():
                connection.execute(
                    sql.SQL(
                        "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}"
                    ).format(
                        sql.Identifier(role),
                        sql.Literal(credentials[key]),
                    )
                )
            connection.execute(
                sql.SQL("ALTER ROLE {} NOSUPERUSER NOCREATEDB NOCREATEROLE").format(
                    sql.Identifier(role)
                )
            )
        for database, owner, runtime in (
            ("loanquality_dev", "loanquality_migrator", "loanquality_app"),
            ("loanquality_test", "loanquality_test", "loanquality_test_runtime"),
        ):
            if not connection.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s", (database,)
            ).fetchone():
                connection.execute(
                    sql.SQL("CREATE DATABASE {} OWNER {}").format(
                        sql.Identifier(database), sql.Identifier(owner)
                    )
                )
            connection.execute(
                sql.SQL("ALTER DATABASE {} OWNER TO {}").format(
                    sql.Identifier(database), sql.Identifier(owner)
                )
            )
            connection.execute(
                sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(database))
            )
            connection.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}, {}").format(
                    sql.Identifier(database),
                    sql.Identifier(owner),
                    sql.Identifier(runtime),
                )
            )
            connection.execute(
                sql.SQL("REVOKE CREATE, TEMPORARY ON DATABASE {} FROM {}").format(
                    sql.Identifier(database), sql.Identifier(runtime)
                )
            )
    for database, owner, runtime, key in (
        ("loanquality_dev", "loanquality_migrator", "loanquality_app", "migrator"),
        ("loanquality_test", "loanquality_test", "loanquality_test_runtime", "test"),
    ):
        with psycopg.connect(
            host="127.0.0.1",
            hostaddr="127.0.0.1",
            port=PORT,
            user=owner,
            password=credentials[key],
            dbname=database,
            connect_timeout=3,
        ) as connection:
            connection.execute(
                sql.SQL("REVOKE CREATE ON SCHEMA public FROM PUBLIC, {}").format(
                    sql.Identifier(runtime)
                )
            )
            connection.execute(
                sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(runtime))
            )
    for _, role, database, key, _ in URL_TARGETS:
        with psycopg.connect(
            host="127.0.0.1",
            hostaddr="127.0.0.1",
            port=PORT,
            user=role,
            password=credentials[key],
            dbname=database,
            connect_timeout=3,
        ) as connection:
            assert connection.execute("SELECT current_database()").fetchone() == (database,)
    for role, key, forbidden_database in (
        ("loanquality_app", "app", "loanquality_test"),
        ("loanquality_test", "test", "loanquality_dev"),
        ("loanquality_test_runtime", "test_runtime", "loanquality_dev"),
        ("loanquality_migrator", "migrator", "loanquality_test"),
    ):
        try:
            with psycopg.connect(
                host="127.0.0.1",
                hostaddr="127.0.0.1",
                port=PORT,
                user=role,
                password=credentials[key],
                dbname=forbidden_database,
                connect_timeout=3,
            ):
                raise RuntimeError("Development/test database connection isolation failed.")
        except psycopg.OperationalError as error:
            # Authentication-startup errors are wrapped as OperationalError.
            # Only the expected CONNECT denial establishes this isolation check.
            if "permission denied for database" not in str(error):
                raise RuntimeError(
                    "Could not confirm development/test connection isolation."
                ) from None
    print("PostgreSQL ready: isolated development/test databases on 127.0.0.1:55432.")
    print(
        "Four maintenance/runtime roles passed allowed and denied connection checks; schema revisions are managed separately."
    )
    print("Generated credentials are stored only in ignored .env and .local/.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--postgres-bin", type=Path, default=Path(r"C:\Program Files\PostgreSQL\18\bin")
    )
    bootstrap(parser.parse_args().postgres_bin)
