"""Controlled HTTP dependency contracts, retry boundaries and safe typed outcomes."""

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, cast

import httpx
import pytest

from app.services.mock_providers import (
    PROVIDER_KINDS,
    PROVIDER_VERSION,
    SUPPORTED_SCENARIOS,
    ProviderAttempt,
    ProviderRunner,
)

SUBJECT = "SYN-ID-PROVIDER-QA1"
CORRELATION = "qa-provider-request-1"
KEY = "qa-provider-idempotency-1"


@dataclass
class Clock:
    value: float = 0
    sleeps: list[float] = field(default_factory=list)

    def now(self) -> float:
        return self.value

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.value += seconds


def runner(clock: Clock, **changes: Any) -> ProviderRunner:
    return ProviderRunner(sleep=clock.sleep, clock=clock.now, jitter=lambda: 0, **changes)


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        ("IDENTITY", {"verification_status": "VERIFIED", "synthetic_identity_reference": SUBJECT}),
        ("CREDIT", {"verified_credit_score": 760}),
        ("INCOME", {"verified_monthly_income": "60000.00"}),
        ("FRAUD", {"level": "LOW", "indicators": []}),
        ("NOTIFICATION", {"delivery_status": "SENT"}),
    ],
)
def test_five_provider_interfaces_return_typed_controlled_facts(
    kind: str, expected: dict[str, object]
) -> None:
    observed: list[ProviderAttempt] = []
    report = runner(Clock()).run(kind, SUBJECT, CORRELATION, KEY, on_attempt=observed.append)
    assert report.success and report.facts == expected
    assert report.reason_code is None and report.provider_version == PROVIDER_VERSION
    assert report.provider_reference is not None and report.provider_reference.startswith("MOCK-")
    assert list(report.attempts) == observed
    assert report.attempts == (ProviderAttempt(1, "SUCCESS", "PROVIDER_OK", 200, 0),)


@pytest.mark.parametrize("status", ["FAILED", "MANUAL_REVIEW"])
def test_business_verification_outcomes_are_not_technical_failures(status: str) -> None:
    report = runner(Clock()).run("IDENTITY", SUBJECT, CORRELATION, KEY, status)
    assert report.success and report.facts is not None
    assert report.facts["verification_status"] == status
    assert report.attempts[0].http_status == 200 and report.reason_code is None


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_permanent_http_failures_are_not_retried_or_reclassified(status: int) -> None:
    clock = Clock()
    report = runner(clock).run("IDENTITY", SUBJECT, CORRELATION, KEY, f"HTTP_{status}")
    assert not report.success and report.facts is None
    assert report.reason_code == f"PROVIDER_HTTP_{status}"
    assert len(report.attempts) == 1 and report.attempts[0].http_status == status
    assert clock.sleeps == []


@pytest.mark.parametrize("status", [429, 500, 503])
def test_only_configured_transient_http_failures_receive_bounded_retries(status: int) -> None:
    clock = Clock()
    observed: list[ProviderAttempt] = []
    report = runner(clock).run(
        "IDENTITY", SUBJECT, CORRELATION, KEY, f"HTTP_{status}", on_attempt=observed.append
    )
    assert not report.success and report.facts is None
    assert report.reason_code == f"PROVIDER_HTTP_{status}"
    assert [attempt.number for attempt in report.attempts] == [1, 2, 3]
    assert list(report.attempts) == observed
    assert clock.sleeps == ([0.1, 0.1] if status == 429 else [0.01, 0.02])
    assert clock.value <= 0.2


@pytest.mark.parametrize("scenario", ["TIMEOUT", "SLOW"])
def test_timeout_and_slow_modes_have_finite_attempts_and_no_fabricated_facts(scenario: str) -> None:
    clock = Clock()
    report = runner(clock).run("IDENTITY", SUBJECT, CORRELATION, KEY, scenario)
    assert not report.success and report.facts is None and report.provider_reference is None
    assert report.reason_code == "PROVIDER_TIMEOUT" and len(report.attempts) == 3
    assert all(attempt.outcome == "TIMEOUT" for attempt in report.attempts)
    assert clock.value <= 0.331
    if scenario == "SLOW":
        assert [attempt.duration_ms for attempt in report.attempts] == [100, 100, 100]


@pytest.mark.parametrize(
    "scenario",
    ["MALFORMED_JSON", "MISSING_FIELDS", "WRONG_TYPES", "PARTIAL_RESPONSE", "SCHEMA_CHANGE"],
)
def test_broken_response_contracts_stop_without_retry_or_facts(scenario: str) -> None:
    clock = Clock()
    report = runner(clock).run("IDENTITY", SUBJECT, CORRELATION, KEY, scenario)
    assert not report.success and report.facts is None
    assert report.reason_code == "PROVIDER_SCHEMA_INVALID"
    assert len(report.attempts) == 1 and clock.sleeps == []


def test_transient_then_success_is_recovered_with_one_retry() -> None:
    clock = Clock()
    report = runner(clock).run("IDENTITY", SUBJECT, CORRELATION, KEY, "TRANSIENT_THEN_SUCCESS")
    assert report.success and report.facts is not None
    assert [attempt.http_status for attempt in report.attempts] == [503, 200]
    assert clock.sleeps == [0.01]


def test_stable_opaque_idempotency_reference_and_correlation_are_forwarded() -> None:
    requests: list[httpx.Request] = []
    expected = "MOCK-" + hashlib.sha256(f"IDENTITY\x00{KEY}".encode()).hexdigest()[:24].upper()

    def transport(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={
                "provider_reference": expected,
                "provider_version": PROVIDER_VERSION,
                "data": {
                    "verification_status": "VERIFIED",
                    "synthetic_identity_reference": SUBJECT,
                },
            },
        )

    report = runner(Clock(), transport=httpx.MockTransport(transport)).run(
        "IDENTITY", SUBJECT, CORRELATION, KEY
    )
    assert report.success and report.provider_reference == expected
    assert len(requests) == 2
    for request in requests:
        assert request.headers["X-Request-ID"] == CORRELATION
        assert request.headers["Idempotency-Key"] == expected
        assert json.loads(request.content) == {"synthetic_identity_reference": SUBJECT}
        assert KEY not in str(request.url) and SUBJECT not in str(request.url)
        assert request.extensions["timeout"] == {
            "connect": 0.1,
            "read": 0.1,
            "write": 0.1,
            "pool": 0.1,
        }


@pytest.mark.parametrize(
    ("kind", "facts"),
    [
        ("IDENTITY", {"verification_status": "APPROVED"}),
        ("IDENTITY", {"synthetic_identity_reference": "SYN-ID-WRONG"}),
        ("CREDIT", {"verified_credit_score": "760"}),
        ("CREDIT", {"verified_credit_score": True}),
        ("CREDIT", {"verified_credit_score": 901}),
        ("INCOME", {"verified_monthly_income": 60000.0}),
        ("INCOME", {"verified_monthly_income": "-0.01"}),
        ("INCOME", {"verified_monthly_income": "1e4"}),
        ("INCOME", {"verified_monthly_income": "1.001"}),
        ("FRAUD", {"level": "APPROVED"}),
        ("FRAUD", {"indicators": ["DUPLICATE", "DUPLICATE"]}),
        ("FRAUD", {"indicators": ["raw private text"]}),
        ("NOTIFICATION", {"delivery_status": "REJECTED"}),
        ("IDENTITY", {"risk_score": 1}),
    ],
)
def test_wrong_operator_fact_types_or_schema_fail_closed(
    kind: str, facts: dict[str, object]
) -> None:
    report = runner(Clock()).run(kind, SUBJECT, CORRELATION, KEY, facts=facts)
    assert not report.success and report.facts is None
    assert report.reason_code == "PROVIDER_SCHEMA_INVALID" and len(report.attempts) == 1


def test_defaults_do_not_infer_credit_or_income_from_an_applicant_reference() -> None:
    first = "SYN-ID-DECLARED-300"
    second = "SYN-ID-DECLARED-900"
    for kind in ("CREDIT", "INCOME", "FRAUD"):
        low = runner(Clock()).run(kind, first, CORRELATION, KEY)
        high = runner(Clock()).run(kind, second, CORRELATION, KEY)
        assert low.facts == high.facts


def test_controlled_fact_overrides_are_validated_and_canonicalized() -> None:
    income = runner(Clock()).run(
        "INCOME", SUBJECT, CORRELATION, KEY, facts={"verified_monthly_income": "75000"}
    )
    assert income.success and income.facts == {"verified_monthly_income": "75000.00"}


@pytest.mark.parametrize("value", [0, 0.009, 1.001, float("nan"), float("inf"), True])
def test_timeout_configuration_is_bounded(value: float) -> None:
    with pytest.raises(ValueError):
        ProviderRunner(timeout_seconds=value)


@pytest.mark.parametrize("value", [0, 4, True, 2.0])
def test_attempt_configuration_is_bounded(value: object) -> None:
    with pytest.raises(ValueError):
        ProviderRunner(max_attempts=cast(int, value))


@pytest.mark.parametrize("value", [-0.001, 0.101, float("nan"), float("inf"), True])
def test_backoff_configuration_is_bounded(value: float) -> None:
    with pytest.raises(ValueError):
        ProviderRunner(backoff_seconds=value)


def test_maximum_configured_retry_budget_includes_jitter_and_capped_retry_after() -> None:
    clock = Clock()
    provider = ProviderRunner(
        timeout_seconds=1,
        backoff_seconds=0.1,
        sleep=clock.sleep,
        clock=clock.now,
        jitter=lambda: 1,
    )
    report = provider.run("IDENTITY", SUBJECT, CORRELATION, KEY, "SLOW")
    assert not report.success and len(report.attempts) == 3
    assert clock.value <= 3.201
    assert max(clock.sleeps) <= 1 and clock.sleeps.count(0.1) == 2


def test_callback_runs_before_waiting_and_its_storage_failure_is_not_suppressed() -> None:
    clock = Clock()

    def persist(attempt: ProviderAttempt) -> None:
        assert attempt.number == 1 and clock.sleeps == []
        raise RuntimeError("Synthetic persistence failure.")

    with pytest.raises(RuntimeError, match="persistence failure"):
        runner(clock).run("IDENTITY", SUBJECT, CORRELATION, KEY, "HTTP_503", on_attempt=persist)
    assert clock.sleeps == []


def test_scenario_and_kind_allowlists_are_immutable_and_invalid_controls_are_rejected() -> None:
    assert isinstance(SUPPORTED_SCENARIOS, frozenset) and isinstance(PROVIDER_KINDS, frozenset)
    with pytest.raises(ValueError):
        runner(Clock()).run("IDENTITY", SUBJECT, CORRELATION, KEY, "APPLICANT_SELECTS_APPROVAL")
    with pytest.raises(ValueError):
        runner(Clock()).run("BANK", SUBJECT, CORRELATION, KEY)
    with pytest.raises(ValueError):
        runner(Clock()).run("IDENTITY", "REAL-ID-123", CORRELATION, KEY)


def test_redirects_and_connection_errors_do_not_trigger_external_recovery() -> None:
    redirect = httpx.MockTransport(
        lambda _: httpx.Response(302, headers={"Location": "https://outside.invalid"})
    )
    result = runner(Clock(), transport=redirect).run("IDENTITY", SUBJECT, CORRELATION, KEY)
    assert not result.success and result.reason_code == "PROVIDER_HTTP_302"
    assert len(result.attempts) == 1

    def broken(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Synthetic connection failure.", request=request)

    result = runner(Clock(), transport=httpx.MockTransport(broken)).run(
        "IDENTITY", SUBJECT, CORRELATION, KEY
    )
    assert not result.success and result.facts is None
    assert result.reason_code == "PROVIDER_TRANSPORT_ERROR" and len(result.attempts) == 1
