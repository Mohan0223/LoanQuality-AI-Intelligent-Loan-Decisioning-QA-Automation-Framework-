"""Bounded, controlled HTTP simulations; never call a real financial provider.

Scenario/fact selection belongs to server construction or guarded test fixtures.
Neither an applicant reference nor a declared financial value selects an outcome.
Successful transport may carry a legitimate FAILED/MANUAL_REVIEW identity result;
transport/contract failures instead return no facts and a technical reason.
"""

import copy
import hashlib
import math
import re
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from typing import Annotated, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

PROVIDER_VERSION = "DEMO-PROVIDERS-1"
PROVIDER_KINDS = frozenset({"IDENTITY", "CREDIT", "INCOME", "FRAUD", "NOTIFICATION"})
SUPPORTED_SCENARIOS = frozenset(
    {
        "SUCCESS",
        "FAILED",
        "MANUAL_REVIEW",
        "HTTP_400",
        "HTTP_401",
        "HTTP_403",
        "HTTP_404",
        "HTTP_429",
        "HTTP_500",
        "HTTP_503",
        "TIMEOUT",
        "SLOW",
        "MALFORMED_JSON",
        "MISSING_FIELDS",
        "WRONG_TYPES",
        "TRANSIENT_THEN_SUCCESS",
        "PARTIAL_RESPONSE",
        "SCHEMA_CHANGE",
    }
)
RETRYABLE_HTTP_STATUSES = frozenset({429, 500, 503})
MAX_RESPONSE_BYTES = 16384


@dataclass(frozen=True)
class ProviderAttempt:
    number: int
    outcome: str
    code: str
    http_status: int | None
    duration_ms: int


@dataclass(frozen=True)
class ProviderReport:
    success: bool
    facts: dict[str, object] | None
    provider_reference: str | None
    provider_version: str
    reason_code: str | None
    attempts: tuple[ProviderAttempt, ...]


class _StrictBody(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class _Envelope(_StrictBody):
    provider_reference: str = Field(pattern=r"^MOCK-[A-F0-9]{24}$")
    provider_version: Literal["DEMO-PROVIDERS-1"]
    data: dict[str, object]


class _Identity(_StrictBody):
    verification_status: Literal["VERIFIED", "FAILED", "MANUAL_REVIEW"]
    synthetic_identity_reference: str = Field(pattern=r"^SYN-ID-[A-Z0-9][A-Z0-9-]{0,42}$")


class _Credit(_StrictBody):
    verified_credit_score: int = Field(ge=300, le=900)


class _Income(_StrictBody):
    verified_monthly_income: str = Field(pattern=r"^(?:0|[1-9][0-9]{0,15})(?:\.[0-9]{1,2})?$")

    @field_validator("verified_monthly_income")
    @classmethod
    def canonical_money(cls, value: str) -> str:
        with localcontext(Context(prec=34)):
            return format(Decimal(value), ".2f")


Indicator = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{0,63}$")]


class _Fraud(_StrictBody):
    level: Literal["LOW", "MEDIUM", "HIGH", "UNKNOWN"]
    indicators: list[Indicator] = Field(max_length=20)

    @field_validator("indicators")
    @classmethod
    def unique_indicators(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("Indicator codes must be unique.")
        return values


class _Notification(_StrictBody):
    delivery_status: Literal["SENT"]


_FACT_TYPES: dict[str, type[_StrictBody]] = {
    "IDENTITY": _Identity,
    "CREDIT": _Credit,
    "INCOME": _Income,
    "FRAUD": _Fraud,
    "NOTIFICATION": _Notification,
}


def _default_facts(kind: str, subject: str) -> dict[str, object]:
    values: dict[str, dict[str, object]] = {
        "IDENTITY": {
            "verification_status": "VERIFIED",
            "synthetic_identity_reference": subject,
        },
        "CREDIT": {"verified_credit_score": 760},
        "INCOME": {"verified_monthly_income": "60000.00"},
        "FRAUD": {"level": "LOW", "indicators": []},
        "NOTIFICATION": {"delivery_status": "SENT"},
    }
    return values[kind]


class ProviderRunner:
    """Run a deterministic mock HTTP contract with finite calls and retry waits.

    Optional transport/clock/sleep/jitter injection is for isolated unit tests.
    Production construction always creates an HTTPX MockTransport, not a real
    network client. A delay simulation sleeps no longer than one timeout before
    raising. At most three attempts and two capped 0.1-second retry waits occur.
    """

    def __init__(
        self,
        timeout_seconds: float = 0.1,
        max_attempts: int = 3,
        backoff_seconds: float = 0.01,
        *,
        transport: httpx.MockTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        jitter: Callable[[], float] | None = None,
    ) -> None:
        if (
            isinstance(timeout_seconds, bool)
            or not math.isfinite(timeout_seconds)
            or not 0.01 <= timeout_seconds <= 1
            or type(max_attempts) is not int
            or not 1 <= max_attempts <= 3
            or isinstance(backoff_seconds, bool)
            or not math.isfinite(backoff_seconds)
            or not 0 <= backoff_seconds <= 0.1
        ):
            raise ValueError("Unsupported mock provider timeout/retry configuration.")
        if transport is not None and not isinstance(transport, httpx.MockTransport):
            raise ValueError("Only an isolated mock transport is supported.")
        self.timeout_seconds = timeout_seconds
        self.max_attempts = max_attempts
        self.backoff_seconds = backoff_seconds
        self.transport = transport
        self.sleep = sleep
        self.clock = clock
        self.jitter = jitter or (lambda: secrets.randbelow(1001) / 1000)

    def _mock_transport(
        self,
        kind: str,
        subject: str,
        reference: str,
        scenario: str,
        facts: dict[str, object] | None,
    ) -> httpx.MockTransport:
        calls = 0

        def handle(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if scenario == "TIMEOUT":
                raise httpx.ConnectTimeout("Simulated provider timeout.", request=request)
            if scenario == "SLOW":
                self.sleep(self.timeout_seconds)
                raise httpx.ReadTimeout("Simulated provider deadline.", request=request)
            if scenario.startswith("HTTP_"):
                status = int(scenario.removeprefix("HTTP_"))
                return httpx.Response(
                    status,
                    json={"error": "simulated_dependency_failure"},
                    headers={"Retry-After": "999999"} if status == 429 else {},
                )
            if scenario == "TRANSIENT_THEN_SUCCESS" and calls == 1:
                return httpx.Response(503, json={"error": "simulated_transient_failure"})
            if scenario == "MALFORMED_JSON":
                return httpx.Response(
                    200, content=b"{invalid", headers={"Content-Type": "application/json"}
                )
            data = _default_facts(kind, subject)
            if facts is not None:
                data.update(copy.deepcopy(facts))
            if scenario in {"FAILED", "MANUAL_REVIEW"}:
                data["verification_status"] = scenario
            payload: dict[str, object] = {
                "provider_reference": reference,
                "provider_version": PROVIDER_VERSION,
                "data": data,
            }
            if scenario == "MISSING_FIELDS":
                payload.pop("data")
            elif scenario == "PARTIAL_RESPONSE":
                payload["data"] = {}
            elif scenario == "WRONG_TYPES":
                payload["data"] = []
            elif scenario == "SCHEMA_CHANGE":
                payload["provider_version"] = "UNSUPPORTED-PROVIDER-2"
            return httpx.Response(200, json=payload)

        return httpx.MockTransport(handle)

    def _delay(self, attempt: int, retry_after: str | None) -> float:
        delay = min(0.1, self.backoff_seconds * math.pow(2, attempt - 1))
        if retry_after is not None:
            try:
                requested = float(retry_after)
            except ValueError:
                requested = 0
            if math.isfinite(requested) and requested >= 0:
                delay = max(delay, min(0.1, requested))
        random_part = self.jitter()
        if not math.isfinite(random_part) or not 0 <= random_part <= 1:
            raise ValueError("Mock provider jitter must be between zero and one.")
        return min(0.1, delay + delay * 0.25 * random_part)

    @staticmethod
    def _validate(
        response: httpx.Response, kind: str, subject: str, reference: str
    ) -> dict[str, object]:
        if (
            len(response.content) > MAX_RESPONSE_BYTES
            or response.headers.get("Content-Type", "").split(";", 1)[0].lower()
            != "application/json"
        ):
            raise ValueError("Unsupported mock provider response.")
        envelope = _Envelope.model_validate(response.json())
        if envelope.provider_reference != reference:
            raise ValueError("Provider reference mismatch.")
        validated = _FACT_TYPES[kind].model_validate(envelope.data)
        result: dict[str, object] = validated.model_dump(mode="json")
        if kind == "IDENTITY" and result["synthetic_identity_reference"] != subject:
            raise ValueError("Provider subject mismatch.")
        return result

    def run(
        self,
        kind: str,
        subject_reference: str,
        correlation_id: str,
        idempotency_key: str,
        scenario: str = "SUCCESS",
        facts: dict[str, object] | None = None,
        on_attempt: Callable[[ProviderAttempt], None] | None = None,
    ) -> ProviderReport:
        if (
            kind not in PROVIDER_KINDS
            or scenario not in SUPPORTED_SCENARIOS
            or re.fullmatch(r"SYN-ID-[A-Z0-9][A-Z0-9-]{0,42}", subject_reference) is None
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", correlation_id) is None
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", idempotency_key) is None
            or (facts is not None and not isinstance(facts, dict))
            or (kind != "IDENTITY" and scenario in {"FAILED", "MANUAL_REVIEW"})
        ):
            raise ValueError("Unsupported mock provider request or fixture.")
        reference = (
            "MOCK-"
            + hashlib.sha256(f"{kind}\x00{idempotency_key}".encode()).hexdigest()[:24].upper()
        )
        transport = self.transport or self._mock_transport(
            kind, subject_reference, reference, scenario, copy.deepcopy(facts)
        )
        attempts: list[ProviderAttempt] = []
        with httpx.Client(
            transport=transport, timeout=self.timeout_seconds, follow_redirects=False
        ) as client:
            for number in range(1, self.max_attempts + 1):
                began = self.clock()
                status: int | None = None
                retry_after: str | None = None
                result: dict[str, object] | None = None
                retryable = False
                try:
                    response = client.post(
                        f"https://mock.loanquality.invalid/{kind.lower()}",
                        json={"synthetic_identity_reference": subject_reference},
                        headers={"X-Request-ID": correlation_id, "Idempotency-Key": reference},
                    )
                    status = response.status_code
                    if self.clock() - began > self.timeout_seconds:
                        outcome, code, retryable = "TIMEOUT", "PROVIDER_TIMEOUT", True
                    elif status != 200:
                        outcome, code = "HTTP_ERROR", f"PROVIDER_HTTP_{status}"
                        retryable = status in RETRYABLE_HTTP_STATUSES
                        retry_after = response.headers.get("Retry-After")
                    else:
                        result = self._validate(response, kind, subject_reference, reference)
                        outcome, code = "SUCCESS", "PROVIDER_OK"
                except httpx.TimeoutException:
                    outcome, code, retryable = "TIMEOUT", "PROVIDER_TIMEOUT", True
                except httpx.TransportError:
                    outcome, code = "TRANSPORT_ERROR", "PROVIDER_TRANSPORT_ERROR"
                except (ValueError, ValidationError, UnicodeError):
                    outcome, code = "INVALID_RESPONSE", "PROVIDER_SCHEMA_INVALID"
                duration = max(0, round((self.clock() - began) * 1000))
                attempt = ProviderAttempt(number, outcome, code, status, duration)
                attempts.append(attempt)
                if on_attempt is not None:
                    on_attempt(attempt)
                if result is not None:
                    return ProviderReport(
                        True, result, reference, PROVIDER_VERSION, None, tuple(attempts)
                    )
                if not retryable or number == self.max_attempts:
                    return ProviderReport(
                        False, None, None, PROVIDER_VERSION, code, tuple(attempts)
                    )
                self.sleep(self._delay(number, retry_after))
        raise RuntimeError("Mock provider attempts ended unexpectedly.")
