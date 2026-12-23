"""Strict public authentication bodies, with secret inputs redacted in errors."""

import unicodedata
from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from email_validator import EmailNotValidError, validate_email
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

Password = Annotated[SecretStr, Field(min_length=12, max_length=128)]
RoleCode = Literal["APPLICANT", "LOAN_OFFICER", "RISK_ANALYST", "ADMINISTRATOR", "QA_ENGINEER"]


def normalized_email(value: str) -> str:
    try:
        result = validate_email(value.strip(), check_deliverability=False, test_environment=True)
    except EmailNotValidError:
        raise ValueError("Enter a valid email address.") from None
    return result.normalized.lower()


class AuthBody(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class EmailRequest(AuthBody):
    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def validate_email_field(cls, value: str) -> str:
        return normalized_email(value)


class NameBody(AuthBody):
    full_name: str = Field(min_length=1, max_length=150)

    @field_validator("full_name", mode="before")
    @classmethod
    def normalize_full_name(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("Full name must be text.")
        name = unicodedata.normalize("NFC", value).strip()
        if not name or any(unicodedata.category(character).startswith("C") for character in name):
            raise ValueError("Enter a valid full name.")
        return name


class RegisterRequest(EmailRequest, NameBody):
    password: Password
    confirm_password: Password
    accepted_privacy_terms: bool

    @model_validator(mode="after")
    def validate_registration(self) -> Self:
        if not self.accepted_privacy_terms:
            raise ValueError("Accept the privacy notice to register.")
        if self.password.get_secret_value() != self.confirm_password.get_secret_value():
            raise ValueError("Passwords must match.")
        return self


class LoginRequest(EmailRequest):
    password: Password


class TokenRequest(AuthBody):
    token: SecretStr = Field(min_length=32, max_length=256)


class ResetPasswordRequest(TokenRequest):
    new_password: Password
    new_password_confirmation: Password

    @model_validator(mode="after")
    def validate_password_confirmation(self) -> Self:
        if (
            self.new_password.get_secret_value()
            != self.new_password_confirmation.get_secret_value()
        ):
            raise ValueError("Passwords must match.")
        return self


class ChangePasswordRequest(AuthBody):
    current_password: Password
    new_password: Password
    new_password_confirmation: Password

    @model_validator(mode="after")
    def validate_password_confirmation(self) -> Self:
        if (
            self.new_password.get_secret_value()
            != self.new_password_confirmation.get_secret_value()
        ):
            raise ValueError("Passwords must match.")
        return self


class ProfileUpdate(NameBody):
    pass


class UserStatusUpdate(AuthBody):
    is_active: bool


class UserRolesUpdate(AuthBody):
    roles: list[RoleCode] = Field(min_length=1, max_length=5)

    @field_validator("roles")
    @classmethod
    def validate_unique_roles(cls, value: list[RoleCode]) -> list[RoleCode]:
        if len(set(value)) != len(value):
            raise ValueError("Each role must appear once.")
        return value


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid", hide_input_in_errors=True)

    id: UUID
    email: str
    full_name: str
    is_active: bool
    email_verified: bool
    roles: tuple[str, ...] = ()
    created_at: datetime
    updated_at: datetime
