"""A small bounded PostgreSQL pool for genuine database readiness checks."""

import logging
import re

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings

LOGGER = logging.getLogger("loanquality.database")
DATABASE_CREDENTIALS = re.compile(r"(?P<scheme>postgres(?:ql)?(?:\+[^:/\s]+)?://)[^@\s]+@")


def _safe_database_error(error: Exception) -> str:
    """Keep connection diagnostics useful without logging credentials or parameters."""
    message = str(error).splitlines()[0]
    return DATABASE_CREDENTIALS.sub(r"\g<scheme><redacted>@", message)[:300]


class Database:
    """Own a lazy SQLAlchemy pool; construction does not contact PostgreSQL."""

    def __init__(self, settings: Settings) -> None:
        self._engine: Engine = create_engine(
            settings.database_url.get_secret_value(),
            pool_size=3,
            max_overflow=0,
            pool_timeout=3,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 3, "options": "-c statement_timeout=3000"},
            echo=False,
            hide_parameters=True,
        )
        self.sessions: sessionmaker[Session] = sessionmaker(self._engine, expire_on_commit=False)

    def is_ready(self) -> bool:
        """Check PostgreSQL with separate connect, pool, and server-statement bounds.

        These individual limits do not form an absolute end-to-end deadline.
        """
        try:
            with self._engine.connect() as connection:
                return bool(connection.execute(text("SELECT 1")).scalar_one() == 1)
        except (SQLAlchemyError, OSError) as error:
            LOGGER.warning(
                "database_readiness_failed type=%s reason=%s",
                type(error).__name__,
                _safe_database_error(error),
            )
            return False

    def close(self) -> None:
        """Release pooled connections when the application shuts down."""
        self._engine.dispose()
