"""Owned synthetic loan journeys against the real test API and PostgreSQL."""

from pathlib import Path

import pytest
from fixtures.accounts import PASSWORD
from fixtures.artifacts import report_prefix
from flows.applicant import (
    continue_to,
    expect_overview,
    finances,
    person_fields,
    save_draft,
    start_draft,
    verified_account,
)
from playwright.sync_api import expect

pytestmark = [pytest.mark.ui, pytest.mark.database, pytest.mark.regression, pytest.mark.e2e]


def test_five_step_recorded_submission_withdrawal_and_owned_overview(page, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.sign_in(account, PASSWORD)
    expect_overview(page)
    portal.open("/products")
    expect(page.get_by_role("heading", name="Personal loan", exact=True)).to_be_visible()
    expect(page.get_by_text("Published rates are not an offer.", exact=False)).to_be_visible()
    artifacts = Path(__file__).resolve().parents[2] / "reports"
    phase = report_prefix()
    page.locator("#main-content").screenshot(path=str(artifacts / f"{phase}-products.png"))
    loan = start_draft(page, portal)
    person_fields(page)
    continue_to(page, "Financial profile")
    finances(page)
    continue_to(page, "Loan requirements")
    page.get_by_label("Requested amount (INR)", exact=True).fill("150000.25")
    page.get_by_label("Tenure (months)", exact=True).fill("24")
    page.get_by_label("Loan purpose", exact=True).fill("Synthetic training equipment")
    continue_to(page, "Synthetic KYC")
    page.get_by_label("Synthetic KYC reference", exact=True).fill("SYN-KYC-UI1")
    continue_to(page, "Review and submit")
    page.get_by_role("button", name="Validate application", exact=True).click()
    expect(page.get_by_role("status")).to_contain_text("Required application data is complete.")
    page.get_by_role("checkbox", name="I accept the demonstration application terms.").check()
    with page.expect_response(lambda reply: reply.url.endswith("/submit-assessment")) as submitted:
        page.get_by_role("button", name="Submit application", exact=True).click()
    assert submitted.value.status == 200
    data = submitted.value.json()["data"]
    assert data["status"] == "MANUAL_REVIEW" and data["assessment_available"] is True
    expect(page.get_by_role("heading", name="Application details", exact=True)).to_be_visible()
    expect(page.get_by_label("Assessment outcome", exact=True)).to_have_text("Manual review")
    expect(page.get_by_role("heading", name="Frozen submission inputs", exact=True)).to_be_visible()
    expect(page.get_by_text("₹1,50,000.25", exact=True)).to_be_visible()
    page.get_by_label("Withdrawal reason", exact=True).fill("Synthetic browser withdrawal")
    page.get_by_role("button", name="Withdraw application", exact=True).click()
    expect(page.get_by_label("Withdrawal reason", exact=True)).to_have_count(0)
    expect(page.get_by_text("Synthetic browser withdrawal", exact=True)).to_be_visible()
    expect(page.get_by_role("link", name="Continue draft", exact=True)).to_have_count(0)
    portal.open("/overview")
    expect(page.get_by_role("link", name=loan["application_number"], exact=True)).to_be_visible()
    page.get_by_role("link", name=loan["application_number"], exact=True).click()
    expect(page.get_by_text("Synthetic browser withdrawal", exact=True)).to_be_visible()
    persisted = ui_target.connection.execute(
        "SELECT status, requested_amount FROM loan_applications WHERE id=%s", (loan["id"],)
    ).fetchone()
    assert persisted is not None and persisted[0] == "WITHDRAWN"
    assert str(persisted[1]) == "150000.25"


def test_mobile_partial_draft_save_reload_resume_and_owned_filters(page, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.sign_in(account, PASSWORD)
    expect_overview(page)
    page.set_viewport_size({"width": 390, "height": 844})
    loan = start_draft(page, portal, product=None)
    page.get_by_label("Date of birth", exact=True).fill("1995-03-10")
    save_draft(page)
    page.reload()
    expect(page.get_by_label("Date of birth", exact=True)).to_have_value("1995-03-10")
    expect(page.get_by_label("Employment months", exact=True)).to_have_value("")
    person_fields(page, "SYN-PHONE-UI2")
    continue_to(page, "Financial profile")
    finances(page, "0.00")
    page.get_by_label("Declared credit score", exact=True).fill("599")
    save_draft(page)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    portal.open("/applications")
    page.get_by_label("Application reference", exact=True).fill(loan["application_number"])
    page.get_by_label("Application status", exact=True).select_option("DRAFT")
    page.get_by_role("button", name="Search applications", exact=True).click()
    expect(page.get_by_role("link", name=loan["application_number"], exact=True)).to_be_visible()
    page.get_by_role("link", name=loan["application_number"], exact=True).click()
    expect(page.get_by_text("₹0.00", exact=True)).to_be_visible()
    expect(page.get_by_text("599 (unverified)", exact=True)).to_be_visible()
    page.get_by_role("link", name="Continue draft", exact=True).click()
    expect(page.get_by_label("Synthetic phone reference", exact=True)).to_have_value(
        "SYN-PHONE-UI2"
    )
    continue_to(page, "Financial profile")
    expect(page.get_by_label("Monthly income (INR)", exact=True)).to_have_value("0.00")
    expect(page.get_by_label("Declared credit score", exact=True)).to_have_value("599")


def test_reconnect_preserves_unsaved_step_and_save_rebases_shared_profile(page, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.sign_in(account, PASSWORD)
    expect_overview(page)
    start_draft(page, portal)
    person_fields(page)
    continue_to(page, "Financial profile")
    finances(page, "61000.15")
    # Browser online events used to refetch the loan and unmount the draft editor.
    page.evaluate(
        "window.dispatchEvent(new Event('offline')); window.dispatchEvent(new Event('online'))"
    )
    page.evaluate("() => new Promise(resolve => setTimeout(resolve, 300))")
    expect(page.get_by_role("heading", name="Financial profile", exact=True)).to_be_visible()
    expect(page.get_by_label("Monthly income (INR)", exact=True)).to_have_value("61000.15")
    other = page.context.new_page()
    try:
        other.goto(ui_target.base_url + "/applicant-profile")
        expect(other.get_by_label("Synthetic phone reference", exact=True)).to_have_value(
            "SYN-PHONE-UI1"
        )
        other.get_by_label("Synthetic phone reference", exact=True).fill("SYN-PHONE-OTHER")
        other.get_by_role("button", name="Save applicant profile", exact=True).click()
        expect(other.get_by_role("status")).to_contain_text("Applicant profile saved.")
        continue_to(page, "Loan requirements")
        page.get_by_role("button", name="Back", exact=True).click()
        expect(page.get_by_role("heading", name="Financial profile", exact=True)).to_be_visible()
        page.get_by_role("button", name="Back", exact=True).click()
        expect(page.get_by_label("Synthetic phone reference", exact=True)).to_have_value(
            "SYN-PHONE-OTHER"
        )
        page.get_by_label("Employment months", exact=True).fill("49")
        save_draft(page)
        other.reload()
        expect(other.get_by_label("Synthetic phone reference", exact=True)).to_have_value(
            "SYN-PHONE-OTHER"
        )
        expect(other.get_by_label("Employment months", exact=True)).to_have_value("49")
    finally:
        other.close()
