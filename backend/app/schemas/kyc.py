"""Bounded metadata for the app's controlled synthetic document templates."""

import re
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from pydantic import BeforeValidator, field_validator

from app.schemas.loans import LoanBody

DocumentType = Literal[
    "SYNTHETIC_IDENTITY", "MOCK_PAN", "ADDRESS_PROOF", "INCOME_PROOF", "EMPLOYMENT_PROOF"
]
DocumentFormat = Literal["pdf", "png", "jpeg"]


def _expiry(value: object) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        result = value
    elif isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            result = date.fromisoformat(value)
        except ValueError:
            raise ValueError("Use a valid expiry date.") from None
    else:
        raise ValueError("Use an expiry date in YYYY-MM-DD format.")
    today = datetime.now(UTC).date()
    if not today - timedelta(days=3650) <= result <= today + timedelta(days=3650):
        raise ValueError("Use an expiry date within ten years of the current UTC date.")
    return result


class DocumentMetadata(LoanBody):
    document_type: DocumentType
    synthetic_identity_reference: str
    expires_on: Annotated[date, BeforeValidator(_expiry, json_schema_input_type=str)]
    format: DocumentFormat

    @field_validator("synthetic_identity_reference")
    @classmethod
    def synthetic_identity(cls, value: str) -> str:
        if re.fullmatch(r"SYN-ID-[A-Z0-9][A-Z0-9-]{0,42}", value) is None:
            raise ValueError(
                "Use a SYN-ID reference containing uppercase letters, digits or hyphens."
            )
        return value


class KycRequest(LoanBody):
    """An applicant requests a check; outcomes and scenarios are not request fields."""
