"""A small bounded PostgreSQL pool for genuine database readiness checks."""

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings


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
        except (SQLAlchemyError, OSError):
            return False

    def close(self) -> None:
        """Release pooled connections when the application shuts down."""
        self._engine.dispose()
