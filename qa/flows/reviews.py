"""Reusable synthetic review setup through real UI/HTTP and guarded fixture roles."""

from clients.api import write
from fixtures.accounts import PASSWORD
from fixtures.http import assert_status, mutation
from pages.reviews import ReviewPage
from playwright.sync_api import expect

from flows.applicant import expect_overview, prepared_assessment, verified_account


def assigned_review(page, ui_target, grant=True, configure=True):
    owner, portal, loan = prepared_assessment(page, ui_target, 650)
    page.get_by_role("checkbox", name="I accept the demonstration application terms.").check()
    with page.expect_response(lambda reply: reply.url.endswith("/submit-assessment")) as submitted:
        page.get_by_role("button", name="Submit application", exact=True).click()
    assert submitted.value.status == 200
    expect(page.get_by_role("heading", name="Application details", exact=True)).to_be_visible()
    portal.sign_out()
    officer, _ = verified_account(page, ui_target)
    ui_target.promote_owned_account(officer, "LOAN_OFFICER")
    administrator, _ = verified_account(page, ui_target)
    ui_target.promote_owned_account(administrator)
    assert_status(
        mutation(
            ui_target.client,
            "POST",
            "/api/v1/auth/login",
            {"email": administrator.email, "password": PASSWORD},
        ),
        200,
    )
    officer_id = ui_target.connection.execute(
        "SELECT id FROM users WHERE email=%s", (officer.email,)
    ).fetchone()[0]
    path = f"/api/v1/reviews/{loan['id']}"
    if configure:
        assert_status(
            write(ui_target.client, "PUT", path + "/assignment", {"reviewer_id": str(officer_id)}),
            200,
        )
    grant_id = None
    if grant:
        reply = write(
            ui_target.client, "POST", path + "/override-grants", {"reviewer_id": str(officer_id)}
        )
        assert_status(reply, 201)
        grant_id = reply.json()["data"]["id"]
    portal.sign_in(officer, PASSWORD)
    expect_overview(page)
    review = ReviewPage(page, ui_target.base_url)
    if not configure:
        return owner, officer, administrator, portal, loan, review, grant_id
    review.open("/reviews")
    expect(page.get_by_role("link", name=loan["application_number"], exact=True)).to_be_visible()
    page.get_by_role("link", name=loan["application_number"], exact=True).click()
    expect(page.get_by_label("Internal note", exact=True)).to_be_visible()
    return owner, officer, administrator, portal, loan, review, grant_id
