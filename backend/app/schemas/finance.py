"""Strict scenario inputs; saved-loan calculations never accept client overrides."""

import re
from decimal import Decimal, localcontext
from typing import Annotated, Self

from pydantic import BeforeValidator, Field, model_validator

from app.schemas.loans import LoanAmount, LoanBody, Money


def _rate(value: object) -> Decimal:
    if (
        not isinstance(value, str)
        or re.fullmatch(r"(?:0|[1-9][0-9]{0,2})(?:\.[0-9]{1,4})?", value) is None
    ):
        raise ValueError("Use a nonnegative percentage string with up to four decimal places.")
    with localcontext(prec=34):
        return Decimal(value).quantize(Decimal("0.0001"))


Rate = Annotated[Decimal, BeforeValidator(_rate, json_schema_input_type=str), Field(ge=0, le=100)]
FeeRate = Annotated[Decimal, BeforeValidator(_rate, json_schema_input_type=str), Field(ge=0, le=5)]


class CalculationRequest(LoanBody):
    principal: LoanAmount
    annual_interest_rate: Rate
    tenure_months: int = Field(ge=1, le=360)
    monthly_income: Money | None = None
    existing_monthly_debt: Money | None = None
    monthly_expenses: Money | None = None
    processing_fee_percent: FeeRate = Decimal("0.0000")

    @model_validator(mode="after")
    def financial_group(self) -> Self:
        supplied = (
            self.monthly_income is not None,
            self.existing_monthly_debt is not None,
            self.monthly_expenses is not None,
        )
        if any(supplied) and not all(supplied):
            raise ValueError("Provide all three monthly financial values, or omit all three.")
        return self
