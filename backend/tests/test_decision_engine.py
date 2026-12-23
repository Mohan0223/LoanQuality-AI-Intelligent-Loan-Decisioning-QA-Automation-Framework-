"""Decision-table, exact-boundary, policy-safety and historical replay examples."""

import json
from datetime import UTC, datetime
from decimal import Inexact, getcontext, localcontext
from typing import Any, cast

import pytest
from pydantic import ValidationError

from app.services.decision_engine import (
    Condition,
    DecisionFacts,
    Policy,
    Rule,
    default_policy,
    evaluate,
    fraud_assessment,
    snapshot,
    validate_publication,
)


def facts(**changes: Any) -> DecisionFacts:
    return DecisionFacts.model_validate(
        {
            "credit_score": 750,
            "monthly_income": "100000.00",
            "existing_monthly_debt": "25000.00",
            "monthly_payment": "10000.00",
            "kyc_status": "VERIFIED",
            "fraud_level": "LOW",
            **changes,
        }
    )


@pytest.mark.parametrize(
    ("score", "payment", "outcome", "reason"),
    [
        (599, "10000.00", "REJECTED", "CREDIT_SCORE_BELOW_LIMIT"),
        (600, "10000.00", "MANUAL_REVIEW", "MEDIUM_RISK_REVIEW"),
        (749, "10000.00", "MANUAL_REVIEW", "MEDIUM_RISK_REVIEW"),
        (750, "10000.00", "APPROVED", "APPROVED_LOW_RISK"),
        (900, "10000.00", "APPROVED", "APPROVED_LOW_RISK"),
        (750, "10000.01", "MANUAL_REVIEW", "MEDIUM_RISK_REVIEW"),
        (800, "25000.00", "MANUAL_REVIEW", "MEDIUM_RISK_REVIEW"),
        (800, "25000.01", "REJECTED", "PROJECTED_DTI_ABOVE_LIMIT"),
        (599, "30000.00", "REJECTED", "CREDIT_SCORE_BELOW_LIMIT"),
    ],
)
def test_credit_dti_boundaries_and_first_match(
    score: int, payment: str, outcome: str, reason: str
) -> None:
    result = evaluate(default_policy(), facts(credit_score=score, monthly_payment=payment))
    assert result["outcome"] == outcome and result["reason_codes"] == [reason]
    trace = cast(list[dict[str, object]], result["trace"])
    assert len(trace) == 4 and sum(bool(entry["selected"]) for entry in trace) == 1
    if score == 599 and payment == "30000.00":
        assert [entry["rule_id"] for entry in trace if entry["matched"]] == [
            "BR-006",
            "BR-007",
            "BR-009",
        ]


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"monthly_income": "0.00", "credit_score": 500}, "ZERO_INCOME_REVIEW"),
        ({"credit_score": None}, "MISSING_REQUIRED_DATA"),
        ({"monthly_income": None}, "MISSING_REQUIRED_DATA"),
        ({"existing_monthly_debt": None}, "MISSING_REQUIRED_DATA"),
        ({"monthly_payment": None}, "MISSING_REQUIRED_DATA"),
        ({"kyc_status": "FAILED", "credit_score": 500}, "KYC_INCOMPLETE"),
        ({"kyc_status": "PENDING"}, "KYC_INCOMPLETE"),
        ({"kyc_status": "NOT_SUBMITTED"}, "KYC_INCOMPLETE"),
        ({"kyc_status": "EXPIRED"}, "KYC_INCOMPLETE"),
        ({"kyc_status": "MANUAL_REVIEW"}, "KYC_INCOMPLETE"),
        ({"fraud_level": "HIGH", "monthly_payment": "30000.00"}, "FRAUD_REVIEW_REQUIRED"),
        ({"fraud_level": "MEDIUM", "credit_score": 500}, "FRAUD_REVIEW_REQUIRED"),
        ({"fraud_level": "UNKNOWN"}, "FRAUD_REVIEW_REQUIRED"),
    ],
)
def test_required_guards_precede_rejection(changes: dict[str, object], reason: str) -> None:
    result = evaluate(default_policy(), facts(**changes))
    assert result["outcome"] == "MANUAL_REVIEW" and result["reason_codes"] == [reason]
    assert not any(entry["selected"] for entry in cast(list[dict[str, object]], result["trace"]))


@pytest.mark.parametrize(
    "changes",
    [
        {"required_provider_available": False},
        {"kyc_status": "SERVICE_UNAVAILABLE"},
        {"stale_required_evidence": True},
    ],
)
def test_technical_failure_never_creates_business_outcome(changes: dict[str, object]) -> None:
    result = evaluate(default_policy(), facts(credit_score=500, **changes))
    assert result["technical_status"] == "PROCESSING_ERROR"
    assert result["outcome"] is None and result["selected_rule_id"] is None
    assert result["trace"] == []


def test_exact_rational_threshold_is_not_a_display_rounded_ratio() -> None:
    # Both display as 35.00%, but their exact cent ratios straddle the threshold.
    low = evaluate(
        default_policy(),
        facts(
            monthly_income="9999999999999999.99",
            existing_monthly_debt="0.00",
            monthly_payment="3499999999999999.99",
        ),
    )
    high = evaluate(
        default_policy(),
        facts(
            monthly_income="9999999999999999.99",
            existing_monthly_debt="0.00",
            monthly_payment="3500000000000000.00",
        ),
    )
    assert low["outcome"] == "APPROVED" and high["outcome"] == "MANUAL_REVIEW"


def test_hostile_decimal_context_does_not_change_result_or_leak_context() -> None:
    expected = evaluate(default_policy(), facts())
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = True
        assert evaluate(default_policy(), facts()) == expected
        assert getcontext().prec == 2


def test_json_policy_roundtrip_checksum_and_historical_replay() -> None:
    policy = default_policy()
    saved = snapshot(policy, facts(), datetime(2026, 12, 13, tzinfo=UTC))
    copied = json.loads(json.dumps(saved))
    historical = Policy.model_validate_json(json.dumps(copied["policy"]))
    assert historical.checksum == policy.checksum
    assert evaluate(historical, facts()) == copied["result"]
    candidate = Policy(
        version=2,
        rules=(
            Rule(
                id="BR-CANDIDATE",
                priority=1,
                condition=Condition(kind="always"),
                outcome="MANUAL_REVIEW",
                reason_code="CANDIDATE_REVIEW",
            ),
        ),
    )
    assert evaluate(candidate, facts())["outcome"] == "MANUAL_REVIEW"
    assert candidate.checksum != policy.checksum and copied["result"]["outcome"] == "APPROVED"
    with pytest.raises(ValueError):
        snapshot(policy, facts(), datetime(2026, 12, 13))


@pytest.mark.parametrize(
    "changes",
    [
        {"credit_score": True},
        {"credit_score": "750"},
        {"credit_score": 299},
        {"credit_score": 901},
        {"monthly_income": "NaN"},
        {"monthly_income": "-1.00"},
        {"monthly_income": 1000},
        {"monthly_payment": "0.001"},
        {"monthly_income": "01.00"},
        {"required_provider_available": "true"},
        {"fraud_level": "PASS"},
        {"outcome": "APPROVED"},
        {"kyc_status": "verified"},
    ],
)
def test_invalid_fact_types_ranges_and_outcome_injection(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        facts(**changes)


@pytest.mark.parametrize(
    "condition",
    [
        {"kind": "predicate", "field": "__import__", "operator": "eq", "value": "os"},
        {"kind": "predicate", "field": "credit_score", "operator": "eval", "value": 600},
        {"kind": "predicate", "field": "credit_score", "operator": "lt", "value": True},
        {"kind": "predicate", "field": "credit_score", "operator": "lt", "value": "600"},
        {"kind": "predicate", "field": "projected_dti", "operator": "gt", "value": "NaN"},
        {"kind": "predicate", "field": "projected_dti", "operator": "gt", "value": "100.0001"},
        {"kind": "predicate", "field": "fraud_level", "operator": "gt", "value": "LOW"},
        {"kind": "predicate", "field": "kyc_status", "operator": "in", "value": []},
        {"kind": "predicate", "field": "credit_score", "operator": "in", "value": 600},
        {"kind": "predicate", "field": "credit_score", "operator": "is_null", "value": 600},
        {"kind": "not", "children": []},
        {"kind": "all", "children": []},
        {"kind": "always", "value": True},
    ],
)
def test_unsafe_or_ill_typed_conditions_fail_closed(condition: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Condition.model_validate_json(json.dumps(condition))


def test_duplicate_rules_priorities_fallback_and_depth_limits() -> None:
    policy = default_policy()
    with pytest.raises(ValidationError):
        Policy(version=2, rules=policy.rules + (policy.rules[0],))
    with pytest.raises(ValidationError):
        Policy(version=2, rules=policy.rules[:-1])
    nested = Condition(kind="always")
    for _ in range(9):
        nested = Condition(kind="not", children=(nested,))
    with pytest.raises(ValidationError):
        Policy(
            version=2,
            rules=(
                Rule(
                    id="BR-DEEP",
                    priority=1,
                    condition=nested,
                    outcome="REJECTED",
                    reason_code="DEEP_TEST",
                ),
                policy.rules[-1],
            ),
        )


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (300, "HIGH"),
        (599, "HIGH"),
        (600, "MEDIUM"),
        (749, "MEDIUM"),
        (750, "LOW"),
        (900, "LOW"),
        (None, "UNKNOWN"),
    ],
)
def test_credit_risk_category_boundaries(score: int | None, expected: str) -> None:
    risk = cast(dict[str, str], evaluate(default_policy(), facts(credit_score=score))["risk"])
    assert risk["credit"] == expected and risk["combined"] == expected


@pytest.mark.parametrize(
    ("indicators", "provider", "score", "level"),
    [
        ((), "LOW", 0, "LOW"),
        (("SHARED_CONTACT",), "LOW", 50, "MEDIUM"),
        (("SHARED_DEVICE", "DUPLICATE_SYNTHETIC_IDENTITY"), "LOW", 80, "HIGH"),
        (("INCONSISTENT_SYNTHETIC_FACTS",), "LOW", 50, "MEDIUM"),
        ((), "HIGH", 80, "HIGH"),
        ((), "UNKNOWN", None, "UNKNOWN"),
        (("UNKNOWN_PROVIDER_INDICATOR",), "LOW", None, "UNKNOWN"),
    ],
)
def test_synthetic_fraud_uses_maximum_indicator_and_unknown_is_never_low(
    indicators: tuple[str, ...],
    provider: Any,
    score: int | None,
    level: str,
) -> None:
    result = fraud_assessment(indicators, provider)
    assert result["score"] == score and result["level"] == level
    assert result["indicator_codes"] == sorted(set(indicators))


@pytest.mark.parametrize("mutation", ["missing", "credit", "dti", "priority"])
def test_published_approvals_cannot_bypass_product_credit_floor_or_dti_cap(mutation: str) -> None:
    definition = default_policy().model_dump(mode="json")
    rules = definition["rules"]
    if mutation == "missing":
        rules.pop(0)
    elif mutation == "credit":
        rules[0]["condition"]["value"] = 599
    elif mutation == "dti":
        rules[1]["condition"]["value"] = "51"
    else:
        rules[2]["priority"] = 1
    candidate = Policy.model_validate_json(json.dumps(definition))
    with pytest.raises(ValueError):
        validate_publication(candidate)
    validate_publication(default_policy())


@pytest.mark.parametrize(
    ("field", "operator", "operand", "changes", "matched"),
    [
        ("credit_score", "eq", 750, {}, True),
        ("credit_score", "ne", 750, {}, False),
        ("credit_score", "gt", 749, {}, True),
        ("credit_score", "gte", 750, {}, True),
        ("credit_score", "lt", 751, {}, True),
        ("credit_score", "lte", 750, {}, True),
        ("credit_score", "in", (750, 800), {}, True),
        ("credit_score", "not_in", (600, 700), {}, True),
        ("credit_score", "is_null", None, {"credit_score": None}, True),
        ("credit_score", "not_null", None, {}, True),
        ("projected_dti", "eq", "35", {}, True),
        ("projected_dti", "ne", "35", {}, False),
        ("projected_dti", "in", ("35", "50"), {}, True),
        ("zero_income", "eq", False, {}, True),
        ("fraud_level", "in", ("LOW", "MEDIUM"), {}, True),
    ],
)
def test_typed_operator_truth_is_recorded_even_when_a_guard_selects_first(
    field: Any,
    operator: Any,
    operand: Any,
    changes: dict[str, object],
    matched: bool,
) -> None:
    policy = Policy(
        version=2,
        rules=(
            Rule(
                id="BR-OPERATOR",
                priority=1,
                condition=Condition(
                    kind="predicate", field=field, operator=operator, value=operand
                ),
                outcome="MANUAL_REVIEW",
                reason_code="OPERATOR_TEST",
            ),
            default_policy().rules[-1],
        ),
    )
    trace = cast(list[dict[str, object]], evaluate(policy, facts(**changes))["trace"])
    assert trace[0]["matched"] is matched


def test_any_and_not_are_typed_predicates_with_a_bounded_fallback() -> None:
    condition = Condition(
        kind="any",
        children=(
            Condition(kind="predicate", field="credit_score", operator="lt", value=600),
            Condition(
                kind="not",
                children=(
                    Condition(
                        kind="predicate", field="kyc_status", operator="ne", value="VERIFIED"
                    ),
                ),
            ),
        ),
    )
    policy = Policy(
        version=2,
        rules=(
            Rule(
                id="BR-GROUP",
                priority=1,
                condition=condition,
                outcome="MANUAL_REVIEW",
                reason_code="GROUP_TEST",
            ),
            default_policy().rules[-1],
        ),
    )
    assert evaluate(policy, facts())["selected_rule_id"] == "BR-GROUP"
