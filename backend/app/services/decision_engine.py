"""Pure, deterministic synthetic policy evaluation; no I/O or executable expressions."""

import hashlib
import json
import re
from datetime import UTC, datetime
from decimal import Decimal
from fractions import Fraction
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

ALGORITHM_VERSION = "DEMO-DEC-1"
Risk = Literal["LOW", "MEDIUM", "HIGH", "UNKNOWN"]
Outcome = Literal["APPROVED", "REJECTED", "MANUAL_REVIEW"]
KycStatus = Literal[
    "NOT_SUBMITTED",
    "PENDING",
    "VERIFIED",
    "FAILED",
    "EXPIRED",
    "MANUAL_REVIEW",
    "SERVICE_UNAVAILABLE",
]
FieldName = Literal[
    "missing_required_data",
    "zero_income",
    "kyc_status",
    "fraud_level",
    "credit_score",
    "projected_dti",
]
Operator = Literal["eq", "ne", "gt", "gte", "lt", "lte", "in", "not_in", "is_null", "not_null"]
Scalar = str | int | bool | None
Operand = Scalar | tuple[str | int | bool, ...]


class StrictModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True, hide_input_in_errors=True)


class Condition(StrictModel):
    """Bounded, typed JSON predicate tree; field and operator names are closed sets."""

    kind: Literal["predicate", "all", "any", "not", "always"]
    field: FieldName | None = None
    operator: Operator | None = None
    value: Operand = None
    children: tuple["Condition", ...] = ()

    @model_validator(mode="after")
    def valid_shape(self) -> Self:
        if self.kind == "predicate":
            if self.field is None or self.operator is None or self.children:
                raise ValueError("A predicate needs a field/operator and no children.")
            values = self.value if isinstance(self.value, tuple) else [self.value]
            if self.operator in {"is_null", "not_null"}:
                if self.value is not None:
                    raise ValueError("Null checks take no operand.")
                return self
            if isinstance(self.value, tuple) != (self.operator in {"in", "not_in"}):
                raise ValueError("Membership requires an operand list.")
            if not values or len(values) > 16:
                raise ValueError("Operand lists must have one through sixteen entries.")
            for value in values:
                if self.field in {"missing_required_data", "zero_income"}:
                    valid = type(value) is bool
                elif self.field == "credit_score":
                    valid = type(value) is int and 300 <= value <= 900
                elif self.field == "projected_dti":
                    valid = (
                        isinstance(value, str)
                        and bool(re.fullmatch(r"(?:0|[1-9][0-9]{0,2})(?:\.[0-9]{1,4})?", value))
                        and Decimal(value) <= 100
                    )
                elif self.field == "fraud_level":
                    valid = value in ("LOW", "MEDIUM", "HIGH", "UNKNOWN")
                else:
                    valid = value in (
                        "NOT_SUBMITTED",
                        "PENDING",
                        "VERIFIED",
                        "FAILED",
                        "EXPIRED",
                        "MANUAL_REVIEW",
                        "SERVICE_UNAVAILABLE",
                    )
                if not valid:
                    raise ValueError("The operand does not match the field type/range.")
            if self.field not in {"credit_score", "projected_dti"} and self.operator in {
                "gt",
                "gte",
                "lt",
                "lte",
            }:
                raise ValueError("Ordering requires a numeric field.")
        else:
            if self.field is not None or self.operator is not None or self.value is not None:
                raise ValueError("Groups and fallback have no predicate fields.")
            size = len(self.children)
            if (self.kind == "always" and size) or (self.kind == "not" and size != 1):
                raise ValueError("Invalid child count.")
            if self.kind in {"all", "any"} and not 1 <= size <= 16:
                raise ValueError("Groups need one through sixteen children.")
        return self


class Rule(StrictModel):
    id: str = Field(pattern=r"^BR-[A-Z0-9-]{3,32}$")
    priority: int = Field(ge=1, le=1000)
    condition: Condition
    outcome: Outcome
    reason_code: str = Field(pattern=r"^[A-Z][A-Z0-9_]{2,63}$")


class Policy(StrictModel):
    code: Literal["DEMO-POLICY"] = "DEMO-POLICY"
    version: int = Field(ge=1, le=1000000)
    rules: tuple[Rule, ...] = Field(min_length=1, max_length=32)

    @model_validator(mode="after")
    def bounded_policy(self) -> Self:
        if len({rule.id for rule in self.rules}) != len(self.rules):
            raise ValueError("Rule identifiers must be unique.")
        if len({rule.priority for rule in self.rules}) != len(self.rules):
            raise ValueError("Rule priorities must be unique.")
        ordered = sorted(self.rules, key=lambda rule: rule.priority)
        if any(
            rule.id in {"BR-003-ZERO", "BR-003-MISSING", "BR-004", "BR-005"} for rule in ordered
        ):
            raise ValueError("Mandatory guard identifiers are reserved.")
        if ordered[-1].condition.kind != "always" or ordered[-1].outcome != "MANUAL_REVIEW":
            raise ValueError("The final rule must be an unconditional manual-review fallback.")
        if any(rule.condition.kind == "always" for rule in ordered[:-1]):
            raise ValueError("An unconditional rule may only be the final fallback.")
        nodes = 0

        def visit(condition: Condition, depth: int) -> None:
            nonlocal nodes
            nodes += 1
            if depth > 8 or nodes > 128:
                raise ValueError("The policy exceeds its depth/node bound.")
            for child in condition.children:
                visit(child, depth + 1)

        for rule in ordered:
            visit(rule.condition, 1)
        return self

    @property
    def checksum(self) -> str:
        return hashlib.sha256(
            json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()


Money = Annotated[str, Field(pattern=r"^(?:0|[1-9][0-9]{0,17})\.[0-9]{2}$")]


def validate_publication(policy: Policy) -> None:
    """An approval-bearing published policy must honor the current catalog's floor/cap."""
    approvals = [rule.priority for rule in policy.rules if rule.outcome == "APPROVED"]
    if not approvals:
        return  # A conservative review-only candidate cannot bypass eligibility.
    rules = {rule.id: rule for rule in policy.rules}
    floor, cap = rules.get("BR-006"), rules.get("BR-007")
    if floor is None or cap is None:
        raise ValueError("Approval policies require explicit credit and DTI rejection guards.")
    credit, dti = floor.condition, cap.condition
    valid = (
        floor.outcome == cap.outcome == "REJECTED"
        and floor.priority < cap.priority < min(approvals)
        and credit.kind == dti.kind == "predicate"
        and credit.field == "credit_score"
        and credit.operator == "lt"
        and type(credit.value) is int
        and credit.value >= 600
        and dti.field == "projected_dti"
        and dti.operator == "gt"
        and isinstance(dti.value, str)
        and Decimal(dti.value) <= 50
    )
    if not valid:
        raise ValueError(
            "Published approval rules must follow compatible credit/DTI rejection guards."
        )


class DecisionFacts(StrictModel):
    """Verified pipeline facts, or explicitly labeled hypothetical simulation facts."""

    credit_score: int | None = Field(default=None, ge=300, le=900)
    monthly_income: Money | None = None
    existing_monthly_debt: Money | None = None
    monthly_payment: Money | None = None
    kyc_status: KycStatus
    fraud_level: Risk
    required_provider_available: bool = True
    stale_required_evidence: bool = False


def _ratio(facts: DecisionFacts) -> Fraction | None:
    if facts.monthly_income is None or Fraction(facts.monthly_income) == 0:
        return None
    if facts.existing_monthly_debt is None or facts.monthly_payment is None:
        return None
    return (
        (Fraction(facts.existing_monthly_debt) + Fraction(facts.monthly_payment))
        * 100
        / Fraction(facts.monthly_income)
    )


def _fields(facts: DecisionFacts) -> dict[str, object]:
    return {
        "credit_score": facts.credit_score,
        "projected_dti": _ratio(facts),
        "zero_income": facts.monthly_income is not None and Fraction(facts.monthly_income) == 0,
        "missing_required_data": any(
            value is None
            for value in (
                facts.credit_score,
                facts.monthly_income,
                facts.existing_monthly_debt,
                facts.monthly_payment,
            )
        ),
        "kyc_status": facts.kyc_status,
        "fraud_level": facts.fraud_level,
    }


def _matches(condition: Condition, fields: dict[str, object]) -> bool:
    if condition.kind == "always":
        return True
    if condition.kind == "all":
        return all(_matches(child, fields) for child in condition.children)
    if condition.kind == "any":
        return any(_matches(child, fields) for child in condition.children)
    if condition.kind == "not":
        return not _matches(condition.children[0], fields)
    assert condition.field is not None
    actual, expected, op = fields[condition.field], condition.value, condition.operator
    if op == "is_null":
        return actual is None
    if op == "not_null":
        return actual is not None
    if actual is None:
        return False  # Unknown numeric facts never satisfy inequality or not-in.
    values = expected if isinstance(expected, tuple) else [expected]
    normalized = [
        Fraction(str(value)) if condition.field == "projected_dti" else value for value in values
    ]
    if op in {"in", "not_in"}:
        contained = actual in normalized
        return contained if op == "in" else not contained
    expected = normalized[0]  # type: ignore[assignment]
    if op == "eq":
        return actual == expected
    if op == "ne":
        return actual != expected
    # Both operands have already been validated for this numeric field.
    left, right = Fraction(str(actual)), Fraction(str(expected))
    return {"gt": left > right, "gte": left >= right, "lt": left < right, "lte": left <= right}[
        str(op)
    ]


def evaluate(policy: Policy, facts: DecisionFacts) -> dict[str, object]:
    """Technical status is separate; all business predicates are traced in priority order."""
    fields = _fields(facts)
    ratio = _ratio(facts)
    credit = (
        "UNKNOWN"
        if facts.credit_score is None
        else (
            "LOW"
            if facts.credit_score >= 750
            else "MEDIUM"
            if facts.credit_score >= 600
            else "HIGH"
        )
    )
    dti = (
        "UNKNOWN"
        if ratio is None
        else "LOW"
        if ratio <= 35
        else "MEDIUM"
        if ratio <= 50
        else "HIGH"
    )
    combined = (
        "UNKNOWN"
        if "UNKNOWN" in (credit, dti, facts.fraud_level)
        else max((credit, dti, facts.fraud_level), key=("LOW", "MEDIUM", "HIGH").index)
    )
    result: dict[str, object] = {
        "algorithm_version": ALGORITHM_VERSION,
        "policy_code": policy.code,
        "policy_version": policy.version,
        "policy_checksum": policy.checksum,
        "facts": facts.model_dump(mode="json"),
        "risk": {
            "credit": credit,
            "projected_dti": dti,
            "fraud": facts.fraud_level,
            "combined": combined,
        },
        "projected_dti_exact": None
        if ratio is None
        else {"numerator": str(ratio.numerator), "denominator": str(ratio.denominator)},
        "technical_status": "COMPLETED",
        "outcome": None,
        "reason_codes": [],
        "selected_rule_id": None,
        "trace": [],
        "guard_trace": [],
    }
    if (
        not facts.required_provider_available
        or facts.kyc_status == "SERVICE_UNAVAILABLE"
        or facts.stale_required_evidence
    ):
        result.update(
            technical_status="PROCESSING_ERROR",
            reason_codes=["TECHNICAL_PROCESSING_ERROR"],
            risk={
                "credit": "UNKNOWN",
                "projected_dti": "UNKNOWN",
                "fraud": "UNKNOWN",
                "combined": "UNKNOWN",
            },
        )
        return result
    # Mandatory guardrails cannot be weakened by a candidate policy's custom rules.
    guard: tuple[str, str] | None = None
    if fields["zero_income"]:
        guard = ("BR-003-ZERO", "ZERO_INCOME_REVIEW")
    elif fields["missing_required_data"]:
        guard = ("BR-003-MISSING", "MISSING_REQUIRED_DATA")
    elif facts.kyc_status != "VERIFIED":
        guard = ("BR-004", "KYC_INCOMPLETE")
    elif facts.fraud_level != "LOW":
        guard = ("BR-005", "FRAUD_REVIEW_REQUIRED")
    trace = [
        {
            "rule_id": rule.id,
            "priority": rule.priority,
            "matched": _matches(rule.condition, fields),
            "selected": False,
        }
        for rule in sorted(policy.rules, key=lambda rule: rule.priority)
    ]
    if guard:
        result.update(outcome="MANUAL_REVIEW", reason_codes=[guard[1]], selected_rule_id=guard[0])
    else:
        selected = next(index for index, entry in enumerate(trace) if entry["matched"])
        trace[selected]["selected"] = True
        rule = sorted(policy.rules, key=lambda rule: rule.priority)[selected]
        result.update(
            outcome=rule.outcome, reason_codes=[rule.reason_code], selected_rule_id=rule.id
        )
    result["trace"] = trace
    result["guard_trace"] = [
        {
            "rule_id": rule_id,
            "matched": bool(matched),
            "selected": bool(guard and guard[0] == rule_id),
        }
        for rule_id, matched in (
            ("BR-003-ZERO", fields["zero_income"]),
            ("BR-003-MISSING", fields["missing_required_data"]),
            ("BR-004", facts.kyc_status != "VERIFIED"),
            ("BR-005", facts.fraud_level != "LOW"),
        )
    ]
    result["mandatory_guard"] = (
        None if guard is None else {"rule_id": guard[0], "reason_code": guard[1]}
    )
    return result


def fraud_assessment(indicators: tuple[str, ...], provider_level: Risk) -> dict[str, object]:
    """Synthetic review indicators are reproducible signals, never proof of fraud."""
    weights = {
        "SHARED_CONTACT": 50,
        "SHARED_DEVICE": 50,
        "INCONSISTENT_SYNTHETIC_FACTS": 50,
        "DUPLICATE_SYNTHETIC_IDENTITY": 80,
    }
    codes = sorted(set(indicators))
    if len(codes) > 20 or any(
        re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", code) is None for code in codes
    ):
        raise ValueError("Fraud indicators must use bounded synthetic codes.")
    if provider_level == "UNKNOWN" or any(code not in weights for code in codes):
        return {
            "algorithm_version": "DEMO-FRAUD-1",
            "score": None,
            "level": "UNKNOWN",
            "indicator_codes": codes,
        }
    score = max(
        [{"LOW": 0, "MEDIUM": 50, "HIGH": 80}[provider_level]] + [weights[code] for code in codes]
    )
    return {
        "algorithm_version": "DEMO-FRAUD-1",
        "score": score,
        "level": "HIGH" if score >= 80 else "MEDIUM" if score >= 50 else "LOW",
        "indicator_codes": codes,
    }


def default_policy() -> Policy:
    def predicate(field: FieldName, operator: Operator, value: Operand) -> Condition:
        return Condition(kind="predicate", field=field, operator=operator, value=value)

    return Policy(
        version=1,
        rules=(
            Rule(
                id="BR-006",
                priority=40,
                condition=predicate("credit_score", "lt", 600),
                outcome="REJECTED",
                reason_code="CREDIT_SCORE_BELOW_LIMIT",
            ),
            Rule(
                id="BR-007",
                priority=50,
                condition=predicate("projected_dti", "gt", "50"),
                outcome="REJECTED",
                reason_code="PROJECTED_DTI_ABOVE_LIMIT",
            ),
            Rule(
                id="BR-008",
                priority=60,
                condition=Condition(
                    kind="all",
                    children=(
                        predicate("credit_score", "gte", 750),
                        predicate("projected_dti", "lte", "35"),
                    ),
                ),
                outcome="APPROVED",
                reason_code="APPROVED_LOW_RISK",
            ),
            Rule(
                id="BR-009",
                priority=70,
                condition=Condition(kind="always"),
                outcome="MANUAL_REVIEW",
                reason_code="MEDIUM_RISK_REVIEW",
            ),
        ),
    )


def snapshot(policy: Policy, facts: DecisionFacts, evaluated_at: datetime) -> dict[str, object]:
    if evaluated_at.tzinfo is None:
        raise ValueError("Evaluation time must include a timezone.")
    return {
        "schema_version": 1,
        "evaluated_at": evaluated_at.astimezone(UTC).isoformat(),
        "policy": policy.model_dump(mode="json"),
        "result": evaluate(policy, facts),
    }
