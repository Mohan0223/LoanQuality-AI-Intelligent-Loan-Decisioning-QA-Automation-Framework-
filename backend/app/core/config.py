"""Read validated development settings without exposing connection credentials."""

from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Runtime settings for the Phase 1 local application and isolated tests."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_name: str = Field(default="LoanQuality AI", min_length=1, max_length=100)
    app_version: str = "0.1.0"
    app_env: Literal["development", "test", "production"] = "development"
    database_url: SecretStr
    allowed_origins: list[str] = Field(
        default_factory=lambda: ["http://127.0.0.1:5173", "http://localhost:5173"],
        min_length=1,
        max_length=10,
    )

    @field_validator("allowed_origins")
    @classmethod
    def validate_allowed_origins(cls, origins: list[str]) -> list[str]:
        """Allow explicit HTTP origins, not wildcards, paths, or URL credentials."""
        for origin in origins:
            try:
                parsed = urlsplit(origin)
                valid_port = parsed.port is None or 1 <= parsed.port <= 65535
            except ValueError:
                raise ValueError("ALLOWED_ORIGINS must contain valid HTTP origins.") from None
            if (
                origin != origin.strip()
                or "*" in origin
                or parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path
                or parsed.query
                or parsed.fragment
                or not valid_port
            ):
                raise ValueError(
                    "ALLOWED_ORIGINS must be explicit HTTP origins without paths or credentials."
                )
        return list(dict.fromkeys(origins))

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: SecretStr) -> SecretStr:
        """Accept the selected PostgreSQL driver, without printing invalid URLs."""
        try:
            database_url = make_url(value.get_secret_value())
        except (ArgumentError, ValueError):
            raise ValueError("DATABASE_URL must be a valid PostgreSQL connection URL.") from None
        if database_url.drivername != "postgresql+psycopg":
            raise ValueError("DATABASE_URL must use the postgresql+psycopg driver.")
        if not database_url.host or not database_url.database or not database_url.username:
            raise ValueError("DATABASE_URL requires a host, database name, and username.")
        return value
