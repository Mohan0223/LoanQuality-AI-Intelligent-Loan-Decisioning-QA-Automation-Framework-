"""Administrator configuration stays separate from underwriting and stale authority."""

from pathlib import Path

import pytest
from clients.api import write
from fixtures.accounts import PASSWORD
from fixtures.http import assert_status
from flows.applicant import expect_overview
from flows.reviews import assigned_review
from pages.review_administration import ReviewAdministrationPage
from playwright.sync_api import expect

pytestmark = [pytest.mark.ui, pytest.mark.database, pytest.mark.regression, pytest.mark.e2e]


def test_administrator_configures_case_by_labels_without_underwriting_access(page, ui_target):
    _, officer, administrator, portal, loan, review, _ = assigned_review(
        page, ui_target, grant=False, configure=False
    )
    portal.sign_out()
    portal.sign_in(administrator, PASSWORD)
    expect_overview(page)
    administration = ReviewAdministrationPage(page, ui_target.base_url)
    administration.configure(loan["application_number"])
    expect(page.get_by_role("button", name="Assign reviewer", exact=True)).to_be_disabled()
    assert administration.assign(officer).status == 200
    expect(page.get_by_role("button", name="Replace reviewer", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name="Grant override authority", exact=True)).to_be_disabled()
    assert administration.grant().status == 201
    expect(page.get_by_role("button", name="Revoke displayed grant", exact=True)).to_be_visible()
    assert administration.revoke().status == 200
    expect(page.get_by_text("No active override grant", exact=True)).to_be_visible()
    assert administration.grant().status == 201
    expect(page.get_by_role("button", name="Revoke displayed grant", exact=True)).to_be_visible()
    expect(
        page.get_by_role("heading", name="Original synthetic assessment", exact=True)
    ).to_have_count(0)
    page.locator("#main-content").screenshot(
        path=str(Path(__file__).resolve().parents[2] / "reports/phase14-review-administration.png")
    )
    review.open(f"/reviews/{loan['id']}")
    expect(page.get_by_role("heading", name="Access restricted", exact=True)).to_be_visible()
    portal.sign_out()
    portal.sign_in(officer, PASSWORD)
    expect_overview(page)
    review.navigate(loan["id"])
    expect(page.get_by_label("Internal note", exact=True)).to_be_visible()
    assert (
        review.resolve(
            "APPROVED", "PRIVATE synthetic reviewer reason after administrative configuration."
        ).status
        == 200
    )
    expect(page.get_by_label("Staff final outcome", exact=True)).to_have_text("Approved")
    portal.sign_out()
    portal.sign_in(administrator, PASSWORD)
    expect_overview(page)
    administration.open("/review-assignments")
    expect(page.get_by_role("heading", name="No open review cases", exact=True)).to_be_visible()


def test_stale_and_uncertain_grant_changes_require_reload_without_duplicate_issue(page, ui_target):
    _, officer, administrator, portal, loan, _, _ = assigned_review(page, ui_target)
    portal.sign_out()
    portal.sign_in(administrator, PASSWORD)
    expect_overview(page)
    administration = ReviewAdministrationPage(page, ui_target.base_url)
    administration.configure(loan["application_number"])
    officer_id = ui_target.connection.execute(
        "SELECT id FROM users WHERE email=%s", (officer.email,)
    ).fetchone()[0]
    assert_status(
        write(
            ui_target.client,
            "POST",
            f"/api/v1/reviews/{loan['id']}/override-grants",
            {"reviewer_id": str(officer_id)},
        ),
        201,
    )
    assert administration.grant().status == 409
    expect(page.get_by_role("button", name="Grant override authority", exact=True)).to_have_count(0)
    page.get_by_role("button", name="Reload configuration", exact=True).click()
    expect(page.get_by_role("button", name="Grant override authority", exact=True)).to_be_disabled()
    attempts = []

    def lose_response(route):
        if route.request.method != "POST":
            route.continue_()
            return
        attempts.append(1)
        assert route.fetch().status == 201
        route.abort("failed")

    pattern = f"**/api/v1/reviews/{loan['id']}/override-grants"
    page.route(pattern, lose_response)
    page.get_by_label("Grant duration (hours)", exact=True).fill("2")
    page.get_by_role(
        "checkbox",
        name="I confirm scoped final-decision authority for the current assigned reviewer.",
    ).check()
    page.get_by_role("button", name="Grant override authority", exact=True).click()
    expect(page.get_by_role("alert")).to_contain_text(
        "uncertain requests are not resent automatically"
    )
    page.unroute(pattern, lose_response)
    page.get_by_role("button", name="Reload configuration", exact=True).click()
    expect(page.get_by_role("button", name="Revoke displayed grant", exact=True)).to_be_visible()
    assert attempts == [1]
    assert ui_target.connection.execute(
        "SELECT count(*) FROM review_override_grants WHERE application_id=%s", (loan["id"],)
    ).fetchone() == (3,)
