"""Compose page actions for repeated synthetic setup; tests own business oracles."""

import os

from fixtures.accounts import PASSWORD
from fixtures.kyc import set_provider_scenario
from pages.calculator import CalculatorPage
from pages.kyc import KYCPage
from pages.loans import LoanApplicationPage
from pages.portal import Portal
from playwright.sync_api import expect


def verified_account(page, ui_target):
    account = ui_target.new_account()
    portal = Portal(page, ui_target.base_url)
    portal.register(account, PASSWORD)
    portal.verify(ui_target.token(account, "VERIFY_EMAIL"))
    return account, portal


def expect_overview(page):
    expect(page.get_by_role("heading", name="Overview", exact=True)).to_be_visible()


def loan_page(page):
    return LoanApplicationPage(page, os.environ.get("PLAYWRIGHT_BASE_URL", "http://127.0.0.1:5173"))


def start_draft(page, portal, product="Personal loan"):
    reply = LoanApplicationPage(page, portal.base_url).create_application(product)
    assert reply.status == 201
    return reply.json()["data"]


def person_fields(page, phone="SYN-PHONE-UI1"):
    loan_page(page).enter_person(phone)


def finances(page, income="60000.00"):
    loan_page(page).enter_finances(income)


def continue_to(page, heading):
    loan_page(page).continue_to(heading)


def save_draft(page):
    loan_page(page).save_draft()


def open_case(page, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.sign_in(account, PASSWORD)
    expect_overview(page)
    loan = start_draft(page, portal)
    kyc = KYCPage(page, portal.base_url)
    kyc.navigate(loan["id"])
    expect(kyc.heading("Synthetic KYC")).to_be_visible()
    expect(kyc.status).to_have_text("Not submitted")
    return account, portal, loan


def upload_generated(page, category, format="pdf", expires=None, refresh_succeeds=True):
    kyc = KYCPage(page, os.environ.get("PLAYWRIGHT_BASE_URL", "http://127.0.0.1:5173"))
    reply, content = kyc.upload_document(category, format, expires)
    assert reply.status == 201
    if refresh_succeeds:
        expect(page.get_by_text("Synthetic document uploaded.", exact=True)).to_be_visible()
    else:
        expect(kyc.status).to_have_text("Refresh required")
    return content


def check(page, retry=False, expected=200):
    reply = KYCPage(page, os.environ.get("PLAYWRIGHT_BASE_URL", "http://127.0.0.1:5173")).verify(
        retry
    )
    assert reply.status == expected
    return reply.json()["data"]


def calculator_fields(page, principal="120000.00", rate="0.0000", months="12"):
    CalculatorPage(
        page, os.environ.get("PLAYWRIGHT_BASE_URL", "http://127.0.0.1:5173")
    ).enter_scenario(principal, rate, months)


def calculate_scenario(page):
    reply = CalculatorPage(
        page, os.environ.get("PLAYWRIGHT_BASE_URL", "http://127.0.0.1:5173")
    ).calculate()
    assert reply.status == 200
    return reply.json()["data"]


def saved_calculation(page):
    reply = CalculatorPage(
        page, os.environ.get("PLAYWRIGHT_BASE_URL", "http://127.0.0.1:5173")
    ).calculate(saved=True)
    assert reply.status == 200
    return reply.json()["data"]


def prepared_assessment(page, ui_target, score=760, scenario="SUCCESS"):
    """Build verified synthetic evidence and stop at the review step, without submitting."""
    account, portal = verified_account(page, ui_target)
    portal.sign_in(account, PASSWORD)
    expect_overview(page)
    loan = start_draft(page, portal)
    person_fields(page, "SYN-PHONE-DEC-UI")
    continue_to(page, "Financial profile")
    finances(page, "0.00")
    continue_to(page, "Loan requirements")
    page.get_by_label("Requested amount (INR)", exact=True).fill("100000.00")
    page.get_by_label("Tenure (months)", exact=True).fill("12")
    page.get_by_label("Loan purpose", exact=True).fill("Synthetic assessment journey")
    continue_to(page, "Synthetic KYC")
    page.get_by_label("Synthetic KYC reference", exact=True).fill("SYN-KYC-DEC-UI")
    continue_to(page, "Review and submit")
    portal.open(f"/applications/{loan['id']}/kyc")
    expect(page.get_by_label("KYC status", exact=True)).to_have_text("Not submitted")
    for category in ("SYNTHETIC_IDENTITY", "ADDRESS_PROOF", "INCOME_PROOF"):
        upload_generated(page, category)
    assert check(page)["case"]["status"] == "VERIFIED"
    set_provider_scenario(
        ui_target.connection,
        loan["id"],
        account.email,
        scenario,
        "CREDIT",
        {"verified_credit_score": score} if scenario == "SUCCESS" else None,
    )
    portal.open(f"/applications/{loan['id']}/edit")
    for heading in ("Financial profile", "Loan requirements", "Synthetic KYC", "Review and submit"):
        continue_to(page, heading)
    return account, portal, loan
