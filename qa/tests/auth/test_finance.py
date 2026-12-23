"""Independent financial HTTP contracts and exact cashflow expectations."""

from fractions import Fraction
from uuid import uuid4

import pytest
from clients.api import calculate, complete_owned_draft, scenario, sign_in, write
from fixtures.finance_oracle import assert_cashflow_rate, cents, money, rational_schedule
from fixtures.http import assert_status
from fixtures.http import isolated_auth_target as isolated_auth_target

pytestmark = [pytest.mark.api, pytest.mark.database]
CALCULATOR = "/api/v1/loans/calculate-emi"


def test_scenarios_match_exact_rational_cashflows_without_creating_loans(isolated_auth_target):
    client = sign_in(isolated_auth_target)
    examples = [
        scenario(),
        scenario("100000.00", "12.0000", 12),
        scenario("10000.00", "0.0001", 360),
        scenario("10000.00", "100.0000", 360),
        scenario("5000000.00", "8.5000", 360),
        scenario("10000.00", "0.0000", 6, processing_fee_percent="1.0000"),
    ]
    for body in examples:
        count = body["tenure_months"]
        expected = rational_schedule(body["principal"], body["annual_interest_rate"], count)
        data = calculate(client, body, page=1, page_size=100, paid_installments=count // 2)
        assert data["currency"] == "INR"
        assert data["summary"].items() >= expected["summary"].items()
        rows = list(data["schedule"]["items"])
        assert data["schedule"]["total"] == count
        for page in range(2, (count + 99) // 100 + 1):
            later = calculate(client, body, page=page, page_size=100)
            assert later["summary"] == data["summary"]
            rows.extend(later["schedule"]["items"])
        assert rows == expected["schedule"]
        assert data["remaining_principal"] == {
            "after_installment": count // 2,
            "amount": rows[count // 2 - 1]["closing_principal"],
        }
        fee = cents(
            Fraction(body["principal"]) * Fraction(body.get("processing_fee_percent", "0")) / 100
        )
        assert data["summary"]["processing_fee"] == money(fee)
        assert_cashflow_rate(data, rows)
    # Two simple fixtures are also stated explicitly, independent of the oracle.
    assert rational_schedule("120000.00", "0", 12)["summary"]["emi"] == "10000.00"
    known = rational_schedule("100000.00", "12", 12)["summary"]
    assert known["emi"] == "8884.88"
    assert known["estimated_total_repayment"] == "106618.55"
    assert known["scheduled_total_repayment"] == "106618.53"
    assert client.get("/api/v1/loans").json()["data"]["total"] == 0


def test_exact_dti_neighbors_budget_limits_zero_and_tiny_income(isolated_auth_target):
    client = sign_in(isolated_auth_target)
    for debt, band in (
        ("24999.99", "LOW"),
        ("25000.00", "LOW"),
        ("25000.01", "MEDIUM"),
        ("39999.99", "MEDIUM"),
        ("40000.00", "MEDIUM"),
        ("40000.01", "HIGH"),
    ):
        data = calculate(
            client,
            scenario(
                monthly_income="100000.00", existing_monthly_debt=debt, monthly_expenses="0.00"
            ),
        )
        assert data["affordability"]["projected_dti_band"] == band
    for debt, displayed, band in (
        ("3499999999990000.00", "35.000000000000", "MEDIUM"),
        ("4999999999990000.00", "50.000000000000", "HIGH"),
    ):
        data = calculate(
            client,
            scenario(
                monthly_income="9999999999999999.99",
                existing_monthly_debt=debt,
                monthly_expenses="0.00",
            ),
        )
        assert data["affordability"]["projected_dti_percent"] == displayed
        assert data["affordability"]["projected_dti_band"] == band
    for expenses, state in (
        ("10000.00", "WITHIN_DEMO_LIMITS"),
        ("10000.01", "OUTSIDE_DEMO_LIMITS"),
    ):
        data = calculate(
            client,
            scenario(
                monthly_income="20000.00",
                existing_monthly_debt="0.00",
                monthly_expenses=expenses,
            ),
        )
        assert data["affordability"]["status"] == state
    zero = calculate(
        client,
        scenario(
            monthly_income="0.00",
            existing_monthly_debt="1.00",
            monthly_expenses="2.00",
        ),
    )["affordability"]
    assert zero["status"] == "ZERO_INCOME_REVIEW"
    assert zero["existing_dti_percent"] is None and zero["projected_dti_percent"] is None
    assert zero["annual_loan_to_income_ratio"] is None
    assert "ZERO_INCOME_REVIEW" in zero["reasons"]
    tiny = calculate(
        client,
        scenario(
            monthly_income="0.01",
            existing_monthly_debt="0.00",
            monthly_expenses="0.00",
        ),
    )["affordability"]
    assert tiny["projected_dti_percent"] == "100000000.000000000000"
    assert tiny["status"] == "OUTSIDE_DEMO_LIMITS"


def test_strict_scenario_contract_csrf_and_bounded_schedule(isolated_auth_target):
    client = sign_in(isolated_auth_target)
    assert_status(client.post(CALCULATOR, json=scenario()), 403)
    for changes in (
        {"principal": 120000.0},
        {"principal": "NaN"},
        {"principal": "9999.99"},
        {"annual_interest_rate": 12.0},
        {"annual_interest_rate": "0.00001"},
        {"annual_interest_rate": "101.0000"},
        {"tenure_months": True},
        {"tenure_months": 0},
        {"monthly_income": "1000.00"},
        {"processing_fee_percent": "5.0001"},
        {"emi": "1.00"},
        {"risk_score": 1},
        {"fee_timing": "CAPITALIZED"},
    ):
        assert_status(write(client, "POST", CALCULATOR, scenario(**changes)), 422)
    for query in ("page=0", "page_size=101", "paid_installments=-1", "paid_installments=13"):
        assert_status(write(client, "POST", CALCULATOR + "?" + query, scenario()), 422)
    assert client.get("/api/v1/loans").json()["data"]["total"] == 0


def test_owned_published_rate_frozen_calculation_and_legacy_readonly_recompute(
    isolated_auth_target,
    database_connection,
):
    client = sign_in(isolated_auth_target)
    path, loan = complete_owned_draft(client)
    assert_status(write(client, "PATCH", path, {"annual_interest_rate": "0.0000"}, 2), 422)
    preview = client.get(path + "/calculation")
    assert_status(preview, 200)
    data = preview.json()["data"]
    expected = rational_schedule("100000.00", "12.0000", 12)
    assert data["summary"].items() >= expected["summary"].items()
    assert data["inputs"]["annual_interest_rate"] == "12.0000"
    assert data["input_source"] == "SAVED_DRAFT" and data["stored_at_submission"] is False
    assert client.get(path).json()["data"]["row_version"] == loan["row_version"]
    assert client.get(path + "/history").json()["data"]["total"] == 1
    key = uuid4().hex
    submitted = write(client, "POST", path + "/submit", {"accepted_demo_terms": True}, 2, key)
    assert_status(submitted, 200)
    submitted_data = submitted.json()["data"]
    frozen = client.get(path + "/calculation").json()["data"]
    assert frozen["input_source"] == "FROZEN_SUBMISSION" and frozen["stored_at_submission"]
    assert frozen["summary"] == data["summary"]
    assert (
        submitted_data["submission_snapshot"]["financial_calculation"]["summary"] == data["summary"]
    )
    assert_status(
        write(client, "PATCH", "/api/v1/applicants/me", {"employment_months": 60}, 2), 200
    )
    assert client.get(path + "/calculation").json()["data"] == frozen
    assert (
        write(client, "POST", path + "/submit", {"accepted_demo_terms": True}, 2, key).json()[
            "data"
        ]
        == submitted_data
    )
    # Simulate a pre-Phase6 row only within this fixture's exact owned application.
    database_connection.execute(
        "UPDATE loan_applications SET submission_snapshot = "
        "jsonb_set(submission_snapshot - 'financial_calculation', '{schema_version}', '1') "
        "WHERE id=%s AND applicant_id IN (SELECT id FROM applicants WHERE user_id IN "
        "(SELECT id FROM users WHERE email=%s))",
        (loan["id"], isolated_auth_target[1]),
    )
    database_connection.commit()
    legacy = client.get(path + "/calculation").json()["data"]
    assert legacy["input_source"] == "LEGACY_SUBMISSION_RECOMPUTED"
    assert legacy["stored_at_submission"] is False and legacy["summary"] == data["summary"]
    unchanged = client.get(path).json()["data"]
    assert "financial_calculation" not in unchanged["submission_snapshot"]
    assert unchanged["row_version"] == submitted_data["row_version"]
