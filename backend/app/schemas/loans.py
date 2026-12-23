"""Strict declared-data contracts for synthetic applicant and loan management."""

import re
import unicodedata
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator, model_validator

EmploymentType = Literal["SALARIED", "SELF_EMPLOYED", "STUDENT", "UNEMPLOYED", "RETIRED"]


def _money(value: object) -> Decimal:
    if (
        not isinstance(value, str)
        or re.fullmatch(r"(?:0|[1-9][0-9]{0,15})(?:\.[0-9]{1,2})?", value) is None
    ):
        raise ValueError("Use a nonnegative decimal string with at most two decimal places.")
    return Decimal(value).quantize(Decimal("0.01"))


def _uuid(value: object) -> UUID:
    if isinstance(value, UUID):
        return value
    if not isinstance(value, str):
        raise ValueError("Use a valid identifier.")
    try:
        return UUID(value)
    except ValueError:
        raise ValueError("Use a valid identifier.") from None


def _birth_date(value: object) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        result = value
    elif isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            result = date.fromisoformat(value)
        except ValueError:
            raise ValueError("Use a valid birth date.") from None
    else:
        raise ValueError("Use a birth date in YYYY-MM-DD format.")
    today = datetime.now(UTC).date()
    age = today.year - result.year - ((today.month, today.day) < (result.month, result.day))
    if result > today or not 18 <= age <= 75:
        raise ValueError("The demonstration applicant age must be between 18 and 75.")
    return result


def _text(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("Use text for this field.")
    normalized = unicodedata.normalize("NFC", value).strip()
    if not normalized or any(unicodedata.category(char).startswith("C") for char in normalized):
        raise ValueError("Use nonempty text without control characters.")
    return normalized


Money = Annotated[Decimal, BeforeValidator(_money, json_schema_input_type=str)]
LoanAmount = Annotated[Money, Field(ge=10000, le=5000000)]
Identifier = Annotated[UUID, BeforeValidator(_uuid)]
BirthDate = Annotated[date, BeforeValidator(_birth_date)]
SafeText = Annotated[str, BeforeValidator(_text)]


class LoanBody(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class ApplicantProfilePatch(LoanBody):
    date_of_birth: BirthDate | None = None
    employment_type: EmploymentType | None = None
    employment_months: int | None = Field(default=None, ge=0, le=1200)
    synthetic_phone: SafeText | None = Field(default=None, max_length=20)
    synthetic_address_reference: SafeText | None = Field(default=None, max_length=100)

    @field_validator("synthetic_phone", "synthetic_address_reference")
    @classmethod
    def synthetic_references(cls, value: str | None, info: object) -> str | None:
        if value is None:
            return value
        # The prefixes distinguish deliberately synthetic references from real contact data.
        if re.fullmatch(r"SYN-(?:PHONE|ADDR)-[A-Z0-9][A-Z0-9-]*", value) is None:
            raise ValueError("Use an explicitly synthetic reference.")
        return value

    @model_validator(mode="after")
    def changed_fields(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Provide at least one profile field.")
        if self.synthetic_phone is not None and not self.synthetic_phone.startswith("SYN-PHONE-"):
            raise ValueError("Use a SYN-PHONE reference.")
        if (
            self.synthetic_address_reference is not None
            and not self.synthetic_address_reference.startswith("SYN-ADDR-")
        ):
            raise ValueError("Use a SYN-ADDR reference.")
        return self


class FinancialProfilePatch(LoanBody):
    monthly_income: Money | None = None
    existing_monthly_debt: Money | None = None
    monthly_expenses: Money | None = None
    declared_credit_score: int | None = Field(default=None, ge=300, le=900)


class LoanCreate(LoanBody):
    loan_product_id: Identifier | None = None


class LoanPatch(LoanBody):
    loan_product_id: Identifier | None = None
    requested_amount: LoanAmount | None = None
    tenure_months: int | None = Field(default=None, ge=6, le=360)
    purpose: SafeText | None = Field(default=None, max_length=255)
    financial_profile: FinancialProfilePatch | None = None
    synthetic_kyc_reference: SafeText | None = Field(default=None, max_length=100)

    @field_validator("synthetic_kyc_reference")
    @classmethod
    def synthetic_kyc(cls, value: str | None) -> str | None:
        if value is not None and re.fullmatch(r"SYN-KYC-[A-Z0-9][A-Z0-9-]*", value) is None:
            raise ValueError("Use a SYN-KYC reference.")
        return value

    @model_validator(mode="after")
    def changed_fields(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Provide at least one application field.")
        return self


class LoanSubmit(LoanBody):
    accepted_demo_terms: bool

    @model_validator(mode="after")
    def terms_required(self) -> Self:
        if not self.accepted_demo_terms:
            raise ValueError("Accept the demonstration application terms.")
        return self


class LoanWithdraw(LoanBody):
    reason: SafeText = Field(min_length=1, max_length=255)
