"""Independent examples, exact rational PV oracle and financial invariants."""

from decimal import ROUND_DOWN, Context, Decimal, Inexact, getcontext, localcontext
from fractions import Fraction
from typing import Any, cast

import pytest

from app.services.finance import ALGORITHM_VERSION, calculate


def group(result: dict[str, object], name: str) -> dict[str, object]:
    return cast(dict[str, object], result[name])


def rounded_fraction(value: Fraction, places: int = 2) -> str:
    """Round positive rational numbers with integer arithmetic, without Decimal."""
    factor = 10**places
    units = (2 * value.numerator * factor + value.denominator) // (2 * value.denominator)
    return f"{units // factor}.{units % factor:0{places}d}"


def pv_oracle(principal: str, rate: str, months: int) -> str:
    """Annuity payment from the sum of exact discounted cashflow factors."""
    monthly_rate = Fraction(rate) / 1200
    discount = 1 / (1 + monthly_rate)
    factor = sum((discount**number for number in range(1, months + 1)), Fraction(0))
    return rounded_fraction(Fraction(principal) / factor)


@pytest.mark.parametrize(
    ("principal", "rate", "months"),
    [
        ("120000.00", "0.0000", 12),
        ("10000.00", "0.0000", 6),
        ("100000.00", "12.0000", 12),
        ("150000.25", "12.0000", 24),
        ("5000000.00", "8.5000", 360),
        ("10000.00", "0.0001", 360),
        ("5000000.00", "100.0000", 360),
        ("10000.00", "100.0000", 1),
    ],
)
def test_emi_matches_exact_discounted_cashflow_oracle(
    principal: str, rate: str, months: int
) -> None:
    result = calculate(Decimal(principal), Decimal(rate), months)
    assert group(result, "summary")["emi"] == pv_oracle(principal, rate, months)
    assert result["algorithm_version"] == ALGORITHM_VERSION
    assert result["currency"] == "INR"


@pytest.mark.parametrize(
    ("principal", "rate", "months", "emi", "last", "repayment", "interest", "estimate"),
    [
        ("120000.00", "0.0000", 12, "10000.00", "10000.00", "120000.00", "0.00", "120000.00"),
        ("10000.00", "0.0000", 6, "1666.67", "1666.65", "10000.00", "0.00", "10000.00"),
        ("100000.00", "12.0000", 12, "8884.88", "8884.85", "106618.53", "6618.53", "106618.55"),
        ("10000.00", "0.0001", 360, "27.78", "26.98", "10000.00", "0.00", "10000.15"),
        ("10000.00", "100.0000", 360, "833.33", "10833.33", "309998.80", "299998.80", "300000.00"),
    ],
)
def test_documented_rounding_examples_and_schedule_reconciliation(
    principal: str,
    rate: str,
    months: int,
    emi: str,
    last: str,
    repayment: str,
    interest: str,
    estimate: str,
) -> None:
    result = calculate(Decimal(principal), Decimal(rate), months)
    summary = group(result, "summary")
    assert summary["emi"] == emi
    assert summary["final_installment"] == last
    assert summary["scheduled_total_repayment"] == repayment
    assert summary["scheduled_total_interest"] == interest
    assert summary["estimated_total_repayment"] == estimate
    schedule = cast(list[dict[str, object]], result["schedule"])
    assert len(schedule) == months
    previous = Decimal(principal)
    paid_principal, paid_interest, paid_total = Decimal(0), Decimal(0), Decimal(0)
    for number, row in enumerate(schedule, start=1):
        opening = Decimal(str(row["opening_principal"]))
        payment = Decimal(str(row["payment"]))
        component = Decimal(str(row["principal"]))
        period_interest = Decimal(str(row["interest"]))
        closing = Decimal(str(row["closing_principal"]))
        assert row["installment"] == number
        assert opening == previous
        assert payment == component + period_interest
        assert closing == opening - component
        assert min(opening, payment, component, period_interest, closing) >= 0
        previous = closing
        paid_principal += component
        paid_interest += period_interest
        paid_total += payment
    assert previous == 0
    assert paid_principal == Decimal(principal)
    assert paid_interest == Decimal(interest)
    assert paid_total == Decimal(repayment)
    assert paid_total - paid_principal == paid_interest
    assert "NOT_AN_ELIGIBILITY_DECISION" in cast(list[str], result["warnings"])
    if Decimal(last) > Decimal(emi):
        assert "FINAL_PAYMENT_EXCEEDS_REGULAR" in cast(list[str], result["warnings"])


@pytest.mark.parametrize(
    ("debt", "band", "status"),
    [
        ("24999.99", "LOW", "WITHIN_DEMO_LIMITS"),
        ("25000.00", "LOW", "WITHIN_DEMO_LIMITS"),
        ("25000.01", "MEDIUM", "WITHIN_DEMO_LIMITS"),
        ("39999.99", "MEDIUM", "WITHIN_DEMO_LIMITS"),
        ("40000.00", "MEDIUM", "WITHIN_DEMO_LIMITS"),
        ("40000.01", "HIGH", "OUTSIDE_DEMO_LIMITS"),
    ],
)
def test_exact_dti_threshold_neighbors(debt: str, band: str, status: str) -> None:
    result = calculate(
        Decimal("120000"), Decimal(0), 12, Decimal("100000"), Decimal(debt), Decimal(0)
    )
    affordability = group(result, "affordability")
    assert affordability["projected_dti_band"] == band
    assert affordability["status"] == status
    assert affordability["annual_loan_to_income_ratio"] == "0.100000000000"


@pytest.mark.parametrize(
    ("debt", "shown", "band", "status"),
    [
        ("349999999990000.01", "35.000000000000", "MEDIUM", "WITHIN_DEMO_LIMITS"),
        ("499999999990000.01", "50.000000000000", "HIGH", "OUTSIDE_DEMO_LIMITS"),
    ],
)
def test_reporting_rounding_does_not_control_exact_threshold(
    debt: str, shown: str, band: str, status: str
) -> None:
    result = calculate(
        Decimal("120000"), Decimal(0), 12, Decimal("1000000000000000"), Decimal(debt), Decimal(0)
    )
    affordability = group(result, "affordability")
    assert affordability["projected_dti_percent"] == shown
    assert affordability["projected_dti_band"] == band
    assert affordability["status"] == status


@pytest.mark.parametrize(
    ("expenses", "status", "capacity", "disposable"),
    [
        ("15000.00", "WITHIN_DEMO_LIMITS", "10000.00", "0.00"),
        ("15000.01", "OUTSIDE_DEMO_LIMITS", "9999.99", "-0.01"),
    ],
)
def test_budget_affordability_boundary(
    expenses: str, status: str, capacity: str, disposable: str
) -> None:
    result = calculate(
        Decimal("120000"), Decimal(0), 12, Decimal("30000"), Decimal("5000"), Decimal(expenses)
    )
    affordability = group(result, "affordability")
    assert affordability["status"] == status
    assert affordability["max_affordable_monthly_payment"] == capacity
    assert affordability["disposable_monthly_income"] == disposable


def test_zero_missing_and_tiny_income_are_distinct() -> None:
    missing = group(calculate(Decimal("120000"), Decimal(0), 12), "affordability")
    assert missing["status"] == "NOT_PROVIDED"
    zero = group(
        calculate(Decimal("120000"), Decimal(0), 12, Decimal(0), Decimal(0), Decimal(0)),
        "affordability",
    )
    assert zero["status"] == "ZERO_INCOME_REVIEW"
    assert zero["reasons"] == ["ZERO_INCOME_REVIEW"]
    for name in ("existing_dti_percent", "projected_dti_percent", "annual_loan_to_income_ratio"):
        assert zero[name] is None
    tiny = group(
        calculate(Decimal("120000"), Decimal(0), 12, Decimal("0.01"), Decimal(0), Decimal(0)),
        "affordability",
    )
    assert tiny["projected_dti_percent"] == "100000000.000000000000"
    assert tiny["max_affordable_monthly_payment"] == "0.00"
    assert tiny["status"] == "OUTSIDE_DEMO_LIMITS"


def test_large_signed_aggregate_is_not_truncated_to_input_money_capacity() -> None:
    maximum = Decimal("9999999999999999.99")
    result = calculate(Decimal("120000"), Decimal(0), 12, Decimal("0.01"), maximum, maximum)
    affordability = group(result, "affordability")
    assert affordability["disposable_monthly_income"] == "-20000000000009999.97"
    assert affordability["projected_dti_percent"] == "100000000000099999900.000000000000"


@pytest.mark.parametrize(("rate", "fee"), [("0.0000", "0.0000"), ("12.0000", "1.0000")])
def test_effective_cost_one_payment_has_independent_exact_oracle(rate: str, fee: str) -> None:
    result = calculate(Decimal("10000"), Decimal(rate), 1, processing_fee_percent=Decimal(fee))
    summary = group(result, "summary")
    payment = Fraction(str(summary["scheduled_total_repayment"]))
    proceeds = Fraction(str(summary["net_disbursement"]))
    monthly = payment / proceeds - 1
    cost = group(result, "effective_cost")
    assert cost["monthly_rate_percent"] == rounded_fraction(monthly * 100, 12)
    assert cost["annual_effective_rate_percent"] == rounded_fraction(
        ((1 + monthly) ** 12 - 1) * 100, 12
    )
    assert cost["is_regulatory_apr"] is False
    assert summary["scheduled_total_cost"] == ("0.00" if fee == "0.0000" else "200.00")


def test_context_isolation_includes_hostile_traps_and_precision() -> None:
    expected = calculate(Decimal("100000"), Decimal("12"), 12)
    original = getcontext().copy()
    with localcontext(Context(prec=4, rounding=ROUND_DOWN)) as hostile:
        hostile.traps[Inexact] = True
        actual = calculate(Decimal("100000"), Decimal("12"), 12)
        assert getcontext().prec == 4
        assert getcontext().rounding == ROUND_DOWN
        assert getcontext().traps[Inexact]
    assert actual == expected
    assert getcontext().prec == original.prec
    assert getcontext().rounding == original.rounding


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("principal", 10000.0),
        ("principal", True),
        ("principal", Decimal("NaN")),
        ("principal", Decimal("Infinity")),
        ("principal", Decimal("9999.99")),
        ("principal", Decimal("5000000.01")),
        ("principal", Decimal("10000.001")),
        ("annual_interest_rate", Decimal("-0.0001")),
        ("annual_interest_rate", Decimal("100.0001")),
        ("annual_interest_rate", Decimal("1.00001")),
        ("annual_interest_rate", "12.0000"),
        ("tenure_months", 0),
        ("tenure_months", 361),
        ("tenure_months", 12.0),
        ("tenure_months", True),
        ("monthly_income", Decimal("-0.01")),
        ("monthly_income", Decimal("10000000000000000.00")),
        ("existing_monthly_debt", Decimal("0.001")),
        ("existing_monthly_debt", 0.0),
        ("monthly_expenses", Decimal("sNaN")),
        ("processing_fee_percent", Decimal("-0.0001")),
        ("processing_fee_percent", Decimal("5.0001")),
        ("processing_fee_percent", Decimal("1.00001")),
    ],
)
def test_unsupported_values_fail_clearly(field: str, value: object) -> None:
    arguments: dict[str, object] = {
        "principal": Decimal("10000"),
        "annual_interest_rate": Decimal("12"),
        "tenure_months": 12,
        "monthly_income": Decimal("30000"),
        "existing_monthly_debt": Decimal("5000"),
        "monthly_expenses": Decimal("5000"),
    }
    arguments[field] = value
    with pytest.raises(ValueError):
        calculate(**cast(dict[str, Any], arguments))


def test_partial_financial_profile_is_rejected() -> None:
    with pytest.raises(ValueError, match="all three"):
        calculate(Decimal("10000"), Decimal(0), 12, monthly_income=Decimal(1000))
