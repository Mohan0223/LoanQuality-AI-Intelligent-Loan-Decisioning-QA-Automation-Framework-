"""Independent exact-rational expected values, without application imports.

The payment oracle sums discounted unit cashflows instead of using the service's
closed-form annuity expression. Schedule expectations use integer cents and exact
Fraction interest, so Decimal precision/context cannot mask a service defect.
"""

from decimal import Decimal, localcontext
from fractions import Fraction


def half_up_integer(value: Fraction) -> int:
    if value < 0:
        return -half_up_integer(-value)
    return (2 * value.numerator + value.denominator) // (2 * value.denominator)


def cents(value: Fraction) -> int:
    return half_up_integer(value * 100)


def money(value: int) -> str:
    sign = "-" if value < 0 else ""
    whole, fractional = divmod(abs(value), 100)
    return f"{sign}{whole}.{fractional:02d}"


def rational_schedule(principal: str, annual_rate: str, months: int) -> dict:
    amount = Fraction(principal)
    monthly = Fraction(annual_rate) / 1200
    discount = Fraction(1)
    present_value = Fraction(0)
    for _ in range(months):
        discount /= 1 + monthly
        present_value += discount
    unrounded_payment = amount / present_value
    regular = cents(unrounded_payment)
    balance = cents(amount)
    schedule = []
    for installment in range(1, months + 1):
        opening = balance
        interest = half_up_integer(opening * monthly)
        payment = min(regular, opening + interest) if installment < months else opening + interest
        principal_paid = payment - interest
        balance -= principal_paid
        schedule.append(
            {
                "installment": installment,
                "opening_principal": money(opening),
                "payment": money(payment),
                "interest": money(interest),
                "principal": money(principal_paid),
                "closing_principal": money(balance),
            }
        )
    scheduled = sum(cents(Fraction(item["payment"])) for item in schedule)
    theoretical = cents(unrounded_payment * months)
    return {
        "summary": {
            "emi": money(regular),
            "final_installment": schedule[-1]["payment"],
            "final_adjustment": money(cents(Fraction(schedule[-1]["payment"])) - regular),
            "estimated_total_repayment": money(theoretical),
            "estimated_total_interest": money(theoretical - cents(amount)),
            "scheduled_total_repayment": money(scheduled),
            "scheduled_total_interest": money(scheduled - cents(amount)),
        },
        "schedule": schedule,
    }


def assert_cashflow_rate(result: dict, schedule: list[dict]) -> None:
    """Check the disclosed rate against discounted actual cashflows, not its solver."""
    cost = result["effective_cost"]
    assert cost["convention"] == "UPFRONT_DEDUCTED_MONTH_END_PAYMENTS"
    assert cost["is_regulatory_apr"] is False
    with localcontext(prec=70):
        rate = Decimal(cost["monthly_rate_percent"]) / 100
        present_value = sum(
            Decimal(item["payment"]) / (1 + rate) ** item["installment"] for item in schedule
        )
        # The API reports twelve decimal places in a percentage. This allowance
        # covers that disclosure precision even at the largest supported principal.
        assert abs(present_value - Decimal(result["summary"]["net_disbursement"])) < Decimal(
            "0.0001"
        )
        annual = ((1 + rate) ** 12 - 1) * 100
        assert abs(annual - Decimal(cost["annual_effective_rate_percent"])) < Decimal("0.000000001")
