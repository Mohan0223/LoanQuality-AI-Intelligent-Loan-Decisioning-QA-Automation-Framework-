"""Inspect delivery metadata or retry the local outbox without printing email bodies."""

import argparse
import json
import os
from datetime import UTC, datetime
from typing import Literal

from dotenv import dotenv_values
from pydantic import SecretStr
from sqlalchemy import create_engine, or_, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.auth_config import AuthSettings
from app.core.config import PROJECT_ROOT
from app.models import Notification
from app.services.mailbox import FileMailbox, MailDispatcher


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
        raise ValueError("The outbox requires the selected project runtime database.")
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
    parser.add_argument("action", choices=("list", "retry"))
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument(
        "--force", action="store_true", help="Retry pending mail before its next due time."
    )
    arguments = parser.parse_args()
    if not 1 <= arguments.limit <= 100:
        parser.error("--limit must be between 1 and 100.")
    engine = None
    try:
        environment: Literal["development", "test"] = arguments.environment
        url, database, role, settings = _configuration(environment)
        engine = create_engine(
            url,
            poolclass=NullPool,
            hide_parameters=True,
            connect_args={"hostaddr": "127.0.0.1", "connect_timeout": 3},
        )
        with engine.connect() as connection:
            observed = connection.execute(
                text(
                    "SELECT current_database(), current_user, "
                    "host(inet_server_addr()), inet_server_port()"
                )
            ).one()
            if tuple(observed) != (database, role, "127.0.0.1", 55432):
                raise ValueError(
                    "The connected outbox database does not match its configured target."
                )
        sessions = sessionmaker(bind=engine, expire_on_commit=False, class_=Session)
        with sessions() as session:
            if arguments.action == "list":
                rows = session.scalars(
                    select(Notification)
                    .order_by(Notification.created_at.desc(), Notification.id)
                    .limit(arguments.limit)
                )
                for row in rows:
                    print(
                        json.dumps(
                            {
                                "id": str(row.id),
                                "template": row.template,
                                "status": row.status,
                                "attempts": row.attempts,
                                "next_attempt_at": row.next_attempt_at.isoformat(),
                                "last_error_code": row.last_error_code,
                            }
                        )
                    )
                return 0
            now = datetime.now(UTC)
            statement = select(Notification.id).where(
                Notification.attempts < 5,
                or_(
                    Notification.status == "PENDING",
                    (Notification.status == "SENDING") & (Notification.lease_until <= now),
                ),
            )
            if not arguments.force:
                statement = statement.where(Notification.next_attempt_at <= now)
            identifiers = session.scalars(
                statement.order_by(Notification.next_attempt_at, Notification.id).limit(
                    arguments.limit
                )
            ).all()
        dispatcher = MailDispatcher(
            sessions, settings, FileMailbox(PROJECT_ROOT / ".local" / "mail" / environment)
        )
        delivered = sum(
            dispatcher.send(identifier, force=arguments.force) for identifier in identifiers
        )
        print(json.dumps({"selected": len(identifiers), "delivered": delivered}))
        return 0
    except Exception:
        print("Local outbox operation failed. Check private settings and database availability.")
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
