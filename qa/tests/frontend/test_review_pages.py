"""Real multi-role browser review, applicant privacy and safe refresh/retry behavior."""

from pathlib import Path

import pytest
from clients.api import write
from fixtures.accounts import PASSWORD
from fixtures.http import assert_status
from flows.applicant import expect_overview
from flows.reviews import assigned_review
from playwright.sync_api import expect

pytestmark = [pytest.mark.ui, pytest.mark.database, pytest.mark.regression, pytest.mark.e2e]


@pytest.mark.parametrize("outcome", ["APPROVED", "REJECTED"])
def test_review_events_resolution_and_applicant_public_outcome(page, ui_target, outcome):
    owner, _, _, portal, loan, review, _ = assigned_review(page, ui_target)
    expect(page.get_by_role("button", name="Record final decision", exact=True)).to_be_disabled()
    for kind in ("COMMENT", "EVIDENCE_REQUEST", "RECOMMENDATION"):
        assert review.record_event(kind, f"PRIVATE synthetic {kind.lower()} context.").status == 201
        expect(page.get_by_text("Private review event recorded.", exact=False)).to_be_visible()
        expect(page.get_by_label("Internal note", exact=True)).to_have_value("")
    expect(
        page.get_by_role("list", name="Private review events").get_by_role("listitem")
    ).to_have_count(3)
    if outcome == "APPROVED":
        page.locator("#main-content").screenshot(
            path=str(Path(__file__).resolve().parents[2] / "reports/phase14-review-screen.png")
        )
    assert review.resolve(outcome, "PRIVATE synthetic final underwriting reason.").status == 200
    expect(page.get_by_label("Staff final outcome", exact=True)).to_have_text(outcome.capitalize())
    expect(page.get_by_role("button", name="Record final decision", exact=True)).to_have_count(0)
    page.reload()
    expect(page.get_by_label("Staff final outcome", exact=True)).to_have_text(outcome.capitalize())
    portal.sign_out()
    portal.sign_in(owner, PASSWORD)
    expect_overview(page)
    portal.open(f"/applications/{loan['id']}")
    expect(page.get_by_label("Manual review outcome", exact=True)).to_have_text(
        outcome.capitalize()
    )
    expect(page.get_by_label("Assessment outcome", exact=True)).to_have_text("Manual review")
    expect(page.locator("#main-content")).not_to_contain_text("PRIVATE")
    expect(page.get_by_role("link", name="Assigned reviews", exact=True)).to_have_count(0)
    portal.open(f"/reviews/{loan['id']}")
    expect(page.get_by_role("heading", name="Access restricted", exact=True)).to_be_visible()
    expect(page.locator("#main-content")).not_to_contain_text("PRIVATE")


def test_revision_conflict_requires_reload_and_revoked_assignment_hides_cached_notes(
    page, ui_target
):
    _, _, administrator, _, loan, review, _ = assigned_review(page, ui_target)
    assert review.record_event("COMMENT", "PRIVATE retained synthetic comment.").status == 201
    expect(page.get_by_text("PRIVATE retained synthetic comment.", exact=True)).to_be_visible()
    # A second committed writer advances only the generated application's revision.
    ui_target.connection.execute(
        "UPDATE loan_applications SET row_version=row_version+1 WHERE id=%s", (loan["id"],)
    )
    ui_target.connection.commit()
    assert review.record_event("COMMENT", "PRIVATE stale synthetic comment.").status == 409
    expect(page.get_by_role("button", name="Record private event", exact=True)).to_have_count(0)
    expect(page.get_by_text("PRIVATE retained synthetic comment.", exact=True)).to_have_count(0)
    page.get_by_role("button", name="Reload review", exact=True).click()
    expect(page.get_by_text("PRIVATE retained synthetic comment.", exact=True)).to_be_visible()
    # Give this test's administrator a separate Officer role before reassignment.
    administrator_id = ui_target.connection.execute(
        "SELECT id FROM users WHERE email=%s", (administrator.email,)
    ).fetchone()[0]
    ui_target.connection.execute(
        "INSERT INTO user_roles(user_id,role_id) SELECT %s,id FROM roles WHERE code='LOAN_OFFICER'",
        (administrator_id,),
    )
    ui_target.connection.commit()
    assert_status(
        write(
            ui_target.client,
            "PUT",
            f"/api/v1/reviews/{loan['id']}/assignment",
            {"reviewer_id": str(administrator_id), "replace": True},
        ),
        200,
    )
    page.get_by_role("button", name="Reload review", exact=True).click()
    expect(page.get_by_text("PRIVATE retained synthetic comment.", exact=True)).to_have_count(0)
    expect(page.get_by_role("button", name="Record private event", exact=True)).to_have_count(0)
    expect(page.get_by_role("alert")).to_contain_text("outside your permitted access")


def test_uncertain_committed_event_is_not_retried_and_missing_override_blocks_final_form(
    page, ui_target
):
    _, _, _, _, loan, _, _ = assigned_review(page, ui_target, grant=False)
    expect(page.get_by_role("button", name="Record final decision", exact=True)).to_have_count(0)
    attempts = []

    def lose_response(route):
        if route.request.method != "POST":
            route.continue_()
            return
        attempts.append(1)
        actual = route.fetch()
        assert actual.status == 201
        route.abort("failed")

    page.route(f"**/api/v1/reviews/{loan['id']}/events", lose_response)
    page.get_by_label("Internal note", exact=True).fill(
        "PRIVATE uncertain but committed synthetic comment."
    )
    page.get_by_role("button", name="Record private event", exact=True).click()
    expect(page.get_by_role("alert")).to_contain_text("Reload the review and check its history")
    expect(page.get_by_role("button", name="Record private event", exact=True)).to_have_count(0)
    page.unroute(f"**/api/v1/reviews/{loan['id']}/events", lose_response)
    page.get_by_role("button", name="Reload review", exact=True).click()
    expect(
        page.get_by_text("PRIVATE uncertain but committed synthetic comment.", exact=True)
    ).to_be_visible()
    assert attempts == [1]
    assert ui_target.connection.execute(
        "SELECT count(*) FROM review_events WHERE application_id=%s", (loan["id"],)
    ).fetchone() == (1,)


def test_revoked_grant_and_uncertain_final_response_require_current_read(page, ui_target):
    _, officer, _, _, loan, review, grant_id = assigned_review(page, ui_target)
    path = f"/api/v1/reviews/{loan['id']}"
    assert_status(
        write(ui_target.client, "POST", path + f"/override-grants/{grant_id}/revoke", {}), 200
    )
    assert (
        review.resolve("APPROVED", "PRIVATE synthetic reason after grant revocation.").status == 403
    )
    expect(page.get_by_role("button", name="Record final decision", exact=True)).to_have_count(0)
    page.get_by_role("button", name="Reload review", exact=True).click()
    expect(
        page.get_by_text("Final resolution requires a current scoped override grant.", exact=False)
    ).to_be_visible()
    officer_id = ui_target.connection.execute(
        "SELECT id FROM users WHERE email=%s", (officer.email,)
    ).fetchone()[0]
    assert_status(
        write(
            ui_target.client, "POST", path + "/override-grants", {"reviewer_id": str(officer_id)}
        ),
        201,
    )
    page.get_by_role("button", name="Reload review", exact=True).click()
    expect(page.get_by_role("button", name="Record final decision", exact=True)).to_be_disabled()
    attempts = []

    def lose_response(route):
        if route.request.method != "POST":
            route.continue_()
            return
        attempts.append(1)
        assert route.fetch().status == 200
        route.abort("failed")

    page.route(f"**/api/v1/reviews/{loan['id']}/resolve", lose_response)
    page.get_by_label("Final outcome", exact=True).select_option("APPROVED")
    page.get_by_label("Internal resolution reason", exact=True).fill(
        "PRIVATE uncertain final synthetic reason."
    )
    page.get_by_role(
        "checkbox", name="I confirm this synthetic final decision and its reason."
    ).check()
    page.get_by_role("button", name="Record final decision", exact=True).click()
    expect(page.get_by_role("alert")).to_contain_text("Reload the review and check its history")
    page.unroute(f"**/api/v1/reviews/{loan['id']}/resolve", lose_response)
    page.get_by_role("button", name="Reload review", exact=True).click()
    expect(page.get_by_label("Staff final outcome", exact=True)).to_have_text("Approved")
    expect(page.get_by_role("button", name="Record final decision", exact=True)).to_have_count(0)
    assert attempts == [1]
    assert ui_target.connection.execute(
        "SELECT count(*) FROM review_resolutions WHERE application_id=%s", (loan["id"],)
    ).fetchone() == (1,)
