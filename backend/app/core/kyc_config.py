"""Bounded synthetic KYC settings with independent private document keys."""

import base64
import os
from typing import Literal

from cryptography.fernet import Fernet
from dotenv import dotenv_values
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.config import PROJECT_ROOT


class KycSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_prefix="KYC_",
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_env: Literal["development", "test", "production"]
    document_key: SecretStr
    max_file_bytes: int = Field(default=5 * 1024 * 1024, ge=1024, le=10 * 1024 * 1024)
    max_documents_per_application: int = Field(default=20, ge=5, le=50)
    upload_timeout_seconds: float = Field(default=10, ge=1, le=30)
    provider_timeout_seconds: float = Field(default=0.1, ge=0.01, le=1)
    provider_max_attempts: int = Field(default=3, ge=1, le=3)
    provider_backoff_seconds: float = Field(default=0.01, ge=0, le=0.1)
    verification_lease_seconds: int = Field(default=30, ge=10, le=300)
    retention_days: int = Field(default=30, ge=1, le=365)

    @field_validator("document_key")
    @classmethod
    def valid_key(cls, value: SecretStr) -> SecretStr:
        try:
            raw = value.get_secret_value().encode("ascii")
            if len(raw) != 44:
                raise ValueError
            Fernet(raw)
        except (ValueError, UnicodeError):
            raise ValueError("The document key must be a valid private Fernet key.") from None
        return value

    @property
    def raw_key(self) -> bytes:
        return base64.urlsafe_b64decode(self.document_key.get_secret_value())

    @classmethod
    def for_environment(
        cls, environment: Literal["development", "test", "production"]
    ) -> "KycSettings":
        name = (
            "TEST_DOCUMENT_ENCRYPTION_KEY" if environment == "test" else "DOCUMENT_ENCRYPTION_KEY"
        )
        values = dotenv_values(PROJECT_ROOT / ".env")
        value = os.environ.get(name) or values.get(name)
        if not value:
            raise ValueError("Private document settings are missing; run project setup.")
        return cls(app_env=environment, document_key=SecretStr(value))
