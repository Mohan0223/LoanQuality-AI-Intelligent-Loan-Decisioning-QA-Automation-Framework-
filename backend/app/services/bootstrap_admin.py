"""Interactively create a new local administrator; never modify an existing account."""

import argparse
import getpass
import os
import sys
import warnings
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from dotenv import dotenv_values
from pydantic import SecretStr, ValidationError
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.core.auth_config import AuthSettings
from app.core.config import PROJECT_ROOT
from app.core.security import Security
from app.models import AuditLog, Role, User, UserRole
from app.schemas.auth import RegisterRequest


def _configuration(
    environment: Literal["development", "test"],
) -> tuple[str, str, str, AuthSettings]:
    values = dotenv_values(PROJECT_ROOT / ".env")
    url_name, database, role, prefix = (
        ("DATABASE_URL", "loanquality_dev", "loanquality_app", "")
        if environment == "development"
        else ("TEST_RUNTIME_DATABASE_URL", "loanquality_test", "loanquality_test_runtime", "TEST_")
    )
    url = make_url(os.environ.get(url_name) or values.get(url_name) or "")
    if (
        url.drivername not in {"postgresql", "postgresql+psycopg"}
        or url.host != "127.0.0.1"
        or url.port != 55432
        or url.database != database
        or url.username != role
        or not url.password
        or url.query
    ):
        raise ValueError("The bootstrap requires the selected project runtime database.")
    settings = AuthSettings(
        _env_file=None,
        app_env=environment,
        jwt_secret=SecretStr(
            os.environ.get(f"{prefix}JWT_SECRET") or values.get(f"{prefix}JWT_SECRET") or ""
        ),
        mail_encryption_key=SecretStr(
            os.environ.get(f"{prefix}MAIL_ENCRYPTION_KEY")
            or values.get(f"{prefix}MAIL_ENCRYPTION_KEY")
            or ""
        ),
    )
    return (
        url.set(drivername="postgresql+psycopg").render_as_string(False),
        database,
        role,
        settings,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", choices=("development", "test"), required=True)
    arguments = parser.parse_args()
    if not sys.stdin.isatty():
        print("Run this command in an interactive terminal so passwords remain hidden.")
        return 1
    engine = None
    try:
        environment: Literal["development", "test"] = arguments.environment
        url, database, runtime_role, settings = _configuration(environment)
        print(f"Create a new verified administrator in the local {environment} database.")
        print("The local operator must control the supplied email address.")
        email = input("Email address: ")
        full_name = input("Full name: ")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("Password (12 to 128 characters): ")
            confirmation = getpass.getpass("Confirm password: ")
        accepted = input("Accept the local project privacy notice [y/N]: ").strip().lower() == "y"
        registration = RegisterRequest(
            email=email,
            full_name=full_name,
            password=SecretStr(password),
            confirm_password=SecretStr(confirmation),
            accepted_privacy_terms=accepted,
        )
        password_hash = Security(settings).hash_password(registration.password.get_secret_value())
        del password, confirmation
        engine = create_engine(
            url,
            poolclass=NullPool,
            hide_parameters=True,
            connect_args={
                "hostaddr": "127.0.0.1",
                "connect_timeout": 3,
                "options": "-c statement_timeout=10000 -c lock_timeout=3000",
            },
        )
        identifier = uuid4()
        request_id = str(uuid4())
        now = datetime.now(UTC)
        with Session(engine) as session, session.begin():
            observed = session.execute(
                text(
                    "SELECT current_database(), current_user, "
                    "host(inet_server_addr()), inet_server_port()"
                )
            ).one()
            if tuple(observed) != (database, runtime_role, "127.0.0.1", 55432):
                raise ValueError("The connected database does not match the selected local target.")
            if session.scalar(select(User.id).where(User.email == registration.email)) is not None:
                print("The account already exists. No account or role was changed.")
                return 1
            role_id = session.scalar(select(Role.id).where(Role.code == "ADMINISTRATOR"))
            if role_id is None:
                print("Seed the reviewed application roles before creating an administrator.")
                return 1
            session.add(
                User(
                    id=identifier,
                    email=registration.email,
                    full_name=registration.full_name,
                    password_hash=password_hash,
                    is_active=True,
                    email_verified=True,
                    security_version=1,
                    privacy_accepted_at=now,
                    created_at=now,
                    updated_at=now,
                )
            )
            session.flush()
            session.add(UserRole(user_id=identifier, role_id=role_id, assigned_at=now))
            session.add(
                AuditLog(
                    id=uuid4(),
                    actor_id=None,
                    event_name="auth.administrator_bootstrapped",
                    target_type="user",
                    target_id=identifier,
                    request_id=request_id,
                    details={
                        "source": "interactive_local_cli",
                        "role": "ADMINISTRATOR",
                        "environment": environment,
                    },
                )
            )
        print(f"Local administrator created. User ID: {identifier}; audit request: {request_id}.")
        return 0
    except ValidationError:
        print("Check the email, full name, password confirmation, length, and privacy acceptance.")
        return 1
    except IntegrityError:
        print("The account could not be created. No existing account or role was changed.")
        return 1
    except (EOFError, KeyboardInterrupt):
        print("Administrator creation cancelled.")
        return 1
    except Exception:
        print(
            "Administrator creation failed. Check private settings and local database availability."
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
