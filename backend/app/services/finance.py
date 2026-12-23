"""Versioned synthetic INR estimates; no eligibility decision or regulatory APR.

Nominal annual percentage interest is divided by 1200. Interest is posted at
each month end in cents; the regular payment is the half-up rounded annuity.
The last payment clears the remaining principal and that month's posted interest.
This adjustment can be large for long, high-rate loans whose rounded payment
does not reduce principal. Theoretical annuity estimates and scheduled totals
therefore have separate names. Fees are deducted once from initial proceeds.
Effective cost is the IRR of those actual cent payments and initial net proceeds,
assuming equally spaced months, no dates, taxes, penalties or other charges.
"""

from decimal import ROUND_FLOOR, ROUND_HALF_UP, Context, Decimal, localcontext

ALGORITHM_VERSION = "DEMO-FIN-1"
ROUNDING_POLICY = "DECIMAL34_HALF_UP_MONTHLY_CENTS"
CENT = Decimal("0.01")
RATE_PLACE = Decimal("0.0001")
RATIO_PLACE = Decimal("0.000000000001")
ZERO = Decimal(0)
HUNDRED = Decimal(100)
MAX_MONEY = Decimal("9999999999999999.99")


def _decimal(value: object, minimum: Decimal, maximum: Decimal, places: int, field: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{field} must be a finite Decimal.")
    exponent = value.as_tuple().exponent
    if not isinstance(exponent, int) or exponent < -places or not minimum <= value <= maximum:
        raise ValueError(f"{field} is outside the supported range or precision.")
    return ZERO if value == ZERO else value


def _money(value: Decimal) -> str:
    return format(ZERO if value == ZERO else value, ".2f")


def _ratio(value: Decimal) -> str:
    return format(value.quantize(RATIO_PLACE), ".12f")


def _affordability(
    income: Decimal | None,
    debt: Decimal | None,
    expenses: Decimal | None,
    principal: Decimal,
    payment: Decimal,
) -> dict[str, object]:
    result: dict[str, object] = {
        "status": "NOT_PROVIDED",
        "existing_dti_percent": None,
        "projected_dti_percent": None,
        "projected_dti_band": None,
        "disposable_monthly_income": None,
        "annual_loan_to_income_ratio": None,
        "max_affordable_monthly_payment": None,
        "reasons": ["FINANCIAL_PROFILE_NOT_PROVIDED"],
    }
    if income is None or debt is None or expenses is None:
        return result
    disposable = income - debt - expenses - payment
    capacity = max(ZERO, min(income / 2 - debt, income - debt - expenses))
    result.update(
        disposable_monthly_income=_money(disposable),
        max_affordable_monthly_payment=_money(capacity.quantize(CENT, rounding=ROUND_FLOOR)),
    )
    if income == ZERO:
        result.update(status="ZERO_INCOME_REVIEW", reasons=["ZERO_INCOME_REVIEW"])
        return result
    projected_obligation = debt + payment
    within_35 = HUNDRED * projected_obligation <= Decimal(35) * income
    within_50 = HUNDRED * projected_obligation <= Decimal(50) * income
    reasons: list[str] = []
    if not within_50:
        reasons.append("PROJECTED_DTI_ABOVE_DEMO_LIMIT")
    if disposable < ZERO:
        reasons.append("INSUFFICIENT_MONTHLY_SURPLUS")
    result.update(
        status="WITHIN_DEMO_LIMITS" if not reasons else "OUTSIDE_DEMO_LIMITS",
        existing_dti_percent=_ratio(HUNDRED * debt / income),
        projected_dti_percent=_ratio(HUNDRED * projected_obligation / income),
        projected_dti_band="LOW" if within_35 else "MEDIUM" if within_50 else "HIGH",
        annual_loan_to_income_ratio=_ratio(principal / (Decimal(12) * income)),
        reasons=reasons,
    )
    return result


def _effective_cost(proceeds: Decimal, payments: list[Decimal]) -> dict[str, object]:
    if sum(payments, start=ZERO) == proceeds:
        monthly_rate = ZERO
    else:
        # Every supported scenario has positive proceeds and nonnegative payments.
        # 100% monthly brackets this contract's <=100% nominal annual rate/5% fee.
        low, high = ZERO, Decimal(1)
        for _ in range(128):
            middle = (low + high) / 2
            present_value = ZERO
            divisor = 1 + middle
            for payment in reversed(payments):
                present_value = (present_value + payment) / divisor
            if present_value > proceeds:
                low = middle
            else:
                high = middle
        monthly_rate = (low + high) / 2
    return {
        "convention": "UPFRONT_DEDUCTED_MONTH_END_PAYMENTS",
        "monthly_rate_percent": _ratio(monthly_rate * HUNDRED),
        "annual_effective_rate_percent": _ratio(((1 + monthly_rate) ** 12 - 1) * HUNDRED),
        "is_regulatory_apr": False,
    }


def calculate(
    principal: Decimal,
    annual_interest_rate: Decimal,
    tenure_months: int,
    monthly_income: Decimal | None = None,
    existing_monthly_debt: Decimal | None = None,
    monthly_expenses: Decimal | None = None,
    processing_fee_percent: Decimal = Decimal("0.0000"),
) -> dict[str, object]:
    """Calculate a complete estimate using a fresh, caller-independent context.

    Finance declarations are optional as one complete group. Principal is
    INR 10,000..5,000,000, tenure 1..360 months, nominal annual rate 0..100%,
    and one upfront synthetic processing fee 0..5%. Money has <=2 decimals;
    rates have <=4. Loan adapters enforce their narrower published-product and
    loan-tenure bounds. Returned strings are canonical INR/percent/ratio values.
    """
    with localcontext(Context(prec=34, rounding=ROUND_HALF_UP)):
        principal = _decimal(principal, Decimal(10000), Decimal(5000000), 2, "principal")
        annual_interest_rate = _decimal(
            annual_interest_rate, ZERO, HUNDRED, 4, "annual_interest_rate"
        )
        processing_fee_percent = _decimal(
            processing_fee_percent, ZERO, Decimal(5), 4, "processing_fee_percent"
        )
        if type(tenure_months) is not int or not 1 <= tenure_months <= 360:
            raise ValueError("tenure_months must be an integer between 1 and 360.")
        provided = (
            monthly_income is not None,
            existing_monthly_debt is not None,
            monthly_expenses is not None,
        )
        if any(provided) and not all(provided):
            raise ValueError("Provide all three financial declarations or omit them together.")
        if monthly_income is not None:
            monthly_income = _decimal(monthly_income, ZERO, MAX_MONEY, 2, "monthly_income")
        if existing_monthly_debt is not None:
            existing_monthly_debt = _decimal(
                existing_monthly_debt, ZERO, MAX_MONEY, 2, "existing_monthly_debt"
            )
        if monthly_expenses is not None:
            monthly_expenses = _decimal(monthly_expenses, ZERO, MAX_MONEY, 2, "monthly_expenses")

        monthly_rate = annual_interest_rate / Decimal(1200)
        if monthly_rate == ZERO:
            raw_payment = principal / tenure_months
            estimated_total = principal
        else:
            factor = (1 + monthly_rate) ** tenure_months
            raw_payment = principal * monthly_rate * factor / (factor - 1)
            estimated_total = (raw_payment * tenure_months).quantize(CENT)
        regular_payment = raw_payment.quantize(CENT)
        balance = principal
        payments: list[Decimal] = []
        total_interest = ZERO
        schedule: list[dict[str, object]] = []
        for number in range(1, tenure_months + 1):
            opening = balance
            interest = (opening * monthly_rate).quantize(CENT)
            due = opening + interest
            payment = due if number == tenure_months else min(regular_payment, due)
            principal_payment = payment - interest
            balance = opening - principal_payment
            payments.append(payment)
            total_interest += interest
            schedule.append(
                {
                    "installment": number,
                    "opening_principal": _money(opening),
                    "payment": _money(payment),
                    "interest": _money(interest),
                    "principal": _money(principal_payment),
                    "closing_principal": _money(balance),
                }
            )
        total_repayment = sum(payments, start=ZERO)
        fee = (principal * processing_fee_percent / HUNDRED).quantize(CENT)
        proceeds = principal - fee
        adjustment = payments[-1] - regular_payment
        warnings = ["NOT_AN_ELIGIBILITY_DECISION"]
        if adjustment != ZERO:
            warnings.append("FINAL_INSTALLMENT_ADJUSTED")
        if adjustment > ZERO:
            warnings.append("FINAL_PAYMENT_EXCEEDS_REGULAR")
        return {
            "algorithm_version": ALGORITHM_VERSION,
            "currency": "INR",
            "rounding_policy": ROUNDING_POLICY,
            "inputs": {
                "principal": _money(principal),
                "annual_interest_rate": format(annual_interest_rate, ".4f"),
                "tenure_months": tenure_months,
                "monthly_income": _money(monthly_income) if monthly_income is not None else None,
                "existing_monthly_debt": _money(existing_monthly_debt)
                if existing_monthly_debt is not None
                else None,
                "monthly_expenses": _money(monthly_expenses)
                if monthly_expenses is not None
                else None,
                "processing_fee_percent": format(processing_fee_percent, ".4f"),
            },
            "summary": {
                "emi": _money(regular_payment),
                "final_installment": _money(payments[-1]),
                "final_adjustment": _money(adjustment),
                "estimated_total_repayment": _money(estimated_total),
                "estimated_total_interest": _money(estimated_total - principal),
                "scheduled_total_repayment": _money(total_repayment),
                "scheduled_total_interest": _money(total_interest),
                "processing_fee": _money(fee),
                "net_disbursement": _money(proceeds),
                "scheduled_total_cost": _money(total_interest + fee),
            },
            "affordability": _affordability(
                monthly_income, existing_monthly_debt, monthly_expenses, principal, regular_payment
            ),
            "effective_cost": _effective_cost(proceeds, payments),
            "schedule": schedule,
            "warnings": warnings,
        }
