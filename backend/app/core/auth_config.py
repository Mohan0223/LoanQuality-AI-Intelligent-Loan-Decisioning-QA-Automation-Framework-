"""Authentication-only settings; secrets are validated and never rendered."""

from typing import Literal

from cryptography.fernet import Fernet
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.config import PROJECT_ROOT


class AuthSettings(BaseSettings):
    """Explicit local authentication configuration, independent of database settings."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_env: Literal["development", "test", "production"] = "development"
    jwt_secret: SecretStr
    mail_encryption_key: SecretStr
    jwt_issuer: str = Field(default="loanquality-local", min_length=1, max_length=100)
    jwt_audience: str = Field(default="loanquality-web", min_length=1, max_length=100)
    access_token_expire_minutes: int = Field(default=15, ge=1, le=30)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=30)
    verification_token_expire_minutes: int = Field(default=60, ge=1, le=1440)
    reset_token_expire_minutes: int = Field(default=15, ge=1, le=60)
    login_limit: int = Field(default=5, ge=1, le=100)
    ip_limit: int = Field(default=30, ge=1, le=1000)
    rate_window_seconds: int = Field(default=900, ge=60, le=86400)
    cookie_secure: bool = False
    mail_provider: Literal["file", "resend"] = "file"
    resend_api_key: SecretStr | None = None
    mail_from_address: str | None = None

    @model_validator(mode="after")
    def validate_mail_provider(self) -> "AuthSettings":
        """Require provider credentials only when external delivery is selected."""
        if self.mail_provider == "resend":
            if self.resend_api_key is None or not self.resend_api_key.get_secret_value():
                raise ValueError("RESEND_API_KEY is required when MAIL_PROVIDER=resend.")
            if not self.mail_from_address or not self.mail_from_address.strip():
                raise ValueError("MAIL_FROM_ADDRESS is required when MAIL_PROVIDER=resend.")
        return self

    @field_validator("jwt_secret")
    @classmethod
    def validate_jwt_secret(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 48:
            raise ValueError("JWT_SECRET must contain at least 48 characters.")
        return value

    @field_validator("mail_encryption_key")
    @classmethod
    def validate_mail_encryption_key(cls, value: SecretStr) -> SecretStr:
        try:
            encoded = value.get_secret_value().encode("ascii")
            if len(encoded) != 44:
                raise ValueError
            Fernet(encoded)
        except (ValueError, UnicodeError):
            raise ValueError("MAIL_ENCRYPTION_KEY must be a valid Fernet key.") from None
        return value
