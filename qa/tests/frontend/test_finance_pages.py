"""Server/visible financial agreement, mobile boundaries and recorded estimates."""

from pathlib import Path

import pytest
from fixtures.accounts import PASSWORD
from fixtures.artifacts import report_prefix
from fixtures.finance_oracle import rational_schedule
from flows.applicant import (
    calculate_scenario,
    calculator_fields,
    continue_to,
    expect_overview,
    finances,
    person_fields,
    saved_calculation,
    start_draft,
    verified_account,
)
from playwright.sync_api import expect

pytestmark = [pytest.mark.ui, pytest.mark.database, pytest.mark.regression]


def test_scenario_matches_server_and_clears_previous_values_on_edit(page, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.sign_in(account, PASSWORD)
    expect_overview(page)
    portal.open("/emi-calculator")
    expect(page.get_by_role("heading", name="EMI calculator", exact=True)).to_be_visible()
    artifacts = Path(__file__).resolve().parents[2] / "reports"
    phase = report_prefix()
    page.locator("#main-content").screenshot(path=str(artifacts / f"{phase}-calculator-empty.png"))
    calculator_fields(page)
    page.get_by_label("Monthly income (INR)", exact=True).fill("100000.00")
    page.get_by_label("Existing monthly debt (INR)", exact=True).fill("25000.00")
    page.get_by_label("Monthly expenses (INR)", exact=True).fill("1000.00")
    zero = calculate_scenario(page)
    assert zero["summary"]["emi"] == "10000.00"
    assert zero["affordability"]["projected_dti_band"] == "LOW"
    expect(page.get_by_label("Regular monthly EMI", exact=True)).to_have_text("₹10,000.00")
    expect(page.get_by_label("Projected DTI", exact=True)).to_have_text("35%")
    page.get_by_label("Payments made", exact=True).fill("6")
    page.get_by_role("button", name="Show remaining principal", exact=True).click()
    expect(page.get_by_label("Remaining principal amount", exact=True)).to_have_text("₹60,000.00")
    page.get_by_label("Annual interest rate (%)", exact=True).fill("12.0000")
    expect(page.get_by_label("Regular monthly EMI", exact=True)).to_have_count(0)
    page.get_by_label("Principal (INR)", exact=True).fill("100000.00")
    positive = calculate_scenario(page)
    expected = rational_schedule("100000.00", "12.0000", 12)["summary"]
    assert positive["summary"].items() >= expected.items()
    expect(page.get_by_label("Regular monthly EMI", exact=True)).to_have_text("₹8,884.88")
    expect(page.get_by_label("Final installment", exact=True)).to_have_text("₹8,884.85")
    expect(page.get_by_label("Scheduled total repayment", exact=True)).to_have_text("₹1,06,618.53")
    assert (
        ui_target.connection.execute(
            "SELECT count(*) FROM loan_applications l JOIN applicants a ON a.id=l.applicant_id "
            "JOIN users u ON u.id=a.user_id WHERE u.email=%s",
            (account.email,),
        ).fetchone()[0]
        == 0
    )


def test_mobile_zero_income_balloon_paging_and_paid_off_principal(page, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.sign_in(account, PASSWORD)
    expect_overview(page)
    page.set_viewport_size({"width": 390, "height": 844})
    portal.open("/emi-calculator")
    calculator_fields(page, "10000.00", "100.0000", "360")
    for label in ("Monthly income (INR)", "Existing monthly debt (INR)", "Monthly expenses (INR)"):
        page.get_by_label(label, exact=True).fill("0.00")
    calculated = calculate_scenario(page)
    assert calculated["affordability"]["status"] == "ZERO_INCOME_REVIEW"
    assert calculated["affordability"]["projected_dti_percent"] is None
    expect(page.get_by_text("Zero income requires review", exact=True)).to_be_visible()
    expect(page.get_by_label("Projected DTI", exact=True)).to_have_text("Not available")
    expect(page.get_by_label("Final installment", exact=True)).to_have_text("₹10,833.33")
    expect(
        page.get_by_text("The final installment exceeds the regular EMI.", exact=False)
    ).to_be_visible()
    page.get_by_role("button", name="Next installments", exact=True).click()
    expect(page.get_by_text("Page 2 of 18", exact=True)).to_be_visible()
    expect(page.get_by_role("rowheader", name="21", exact=True)).to_be_visible()
    page.get_by_label("Payments made", exact=True).fill("360")
    page.get_by_role("button", name="Show remaining principal", exact=True).click()
    expect(page.get_by_label("Remaining principal amount", exact=True)).to_have_text("₹0.00")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def test_owned_saved_preview_is_cleared_on_change_and_frozen_on_submission(page, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.sign_in(account, PASSWORD)
    expect_overview(page)
    start_draft(page, portal)
    person_fields(page, "SYN-PHONE-FINUI")
    continue_to(page, "Financial profile")
    finances(page)
    continue_to(page, "Loan requirements")
    page.get_by_label("Requested amount (INR)", exact=True).fill("100000.00")
    page.get_by_label("Tenure (months)", exact=True).fill("12")
    page.get_by_label("Loan purpose", exact=True).fill("Synthetic calculation journey")
    continue_to(page, "Synthetic KYC")
    page.get_by_label("Synthetic KYC reference", exact=True).fill("SYN-KYC-FINUI")
    continue_to(page, "Review and submit")
    original = saved_calculation(page)
    assert original["inputs"]["annual_interest_rate"] == "12.0000"
    expect(page.get_by_label("Regular monthly EMI", exact=True)).to_have_text("₹8,884.88")
    page.get_by_role("button", name="Back", exact=True).click()
    page.get_by_role("button", name="Back", exact=True).click()
    page.get_by_label("Requested amount (INR)", exact=True).fill("120000.00")
    expect(page.get_by_label("Regular monthly EMI", exact=True)).to_have_count(0)
    continue_to(page, "Synthetic KYC")
    continue_to(page, "Review and submit")
    expect(page.get_by_label("Regular monthly EMI", exact=True)).to_have_count(0)
    updated = saved_calculation(page)
    assert updated["summary"]["emi"] == rational_schedule("120000.00", "12", 12)["summary"]["emi"]
    assert updated["summary"]["emi"] != original["summary"]["emi"]
    page.get_by_role("checkbox", name="I accept the demonstration application terms.").check()
    with page.expect_response(
        lambda reply: reply.url.split("?")[0].endswith("/submit-assessment")
    ) as submitted:
        page.get_by_role("button", name="Submit application", exact=True).click()
    assert submitted.value.status == 200
    expect(page.get_by_role("heading", name="Application details", exact=True)).to_be_visible()
    frozen = saved_calculation(page)
    assert frozen["input_source"] == "FROZEN_SUBMISSION"
    assert frozen["stored_at_submission"] is True
    assert frozen["summary"] == updated["summary"]
    expect(
        page.get_by_text("Calculation saved with the recorded submission.", exact=True)
    ).to_be_visible()
