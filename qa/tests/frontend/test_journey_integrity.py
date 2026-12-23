"""Cross-owner, fresh-context and duplicate-effect checks through real browser sessions."""

import re

import pytest
from fixtures.accounts import PASSWORD
from flows.applicant import expect_overview, prepared_assessment, start_draft, verified_account
from pages.loans import ApplicationDetailsPage, ApplicationHistoryPage
from playwright.sync_api import expect

pytestmark = [pytest.mark.ui, pytest.mark.database, pytest.mark.regression, pytest.mark.critical]
API = "http://127.0.0.1:8001"


@pytest.mark.security
@pytest.mark.e2e
def test_second_applicant_cannot_read_first_applicants_draft(page, ui_target):
    account_a, portal = verified_account(page, ui_target)
    portal.sign_in(account_a, PASSWORD)
    expect_overview(page)
    loan = start_draft(page, portal)
    portal.sign_out()
    account_b, portal = verified_account(page, ui_target)
    portal.sign_in(account_b, PASSWORD)
    expect_overview(page)
    portal.open(f"/applications/{loan['id']}")
    expect(page.get_by_role("button", name="Reload application", exact=True)).to_be_visible()
    expect(page.get_by_text(loan["application_number"], exact=True)).to_have_count(0)
    denied = page.request.get(f"{API}/api/v1/loans/{loan['id']}")
    assert denied.status == 404
    assert denied.json()["error"] == {
        "code": "not_found",
        "message": "The application was not found.",
    }
    assert set(denied.json()) == {"error", "request_id"}
    history = ApplicationHistoryPage(page, portal.base_url)
    history.search(reference=loan["application_number"])
    expect(history.application_link(loan["application_number"])).to_have_count(0)
    expect(page.get_by_role("heading", name="No applications found", exact=True)).to_be_visible()


@pytest.mark.security
def test_fresh_browser_context_has_no_previous_applicants_session(page, browser, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.sign_in(account, PASSWORD)
    expect_overview(page)
    other = browser.new_context()
    try:
        assert other.cookies() == []
        anonymous = other.new_page()
        anonymous.goto(ui_target.base_url + "/applications")
        expect(anonymous).to_have_url(re.compile(r"/sign-in(?:\?|$)"))
        expect(anonymous.get_by_role("heading", name="Welcome back", exact=True)).to_be_visible()
        assert other.request.get(API + "/api/v1/auth/me").status == 401
        expect(page.get_by_role("heading", name="Overview", exact=True)).to_be_visible()
    finally:
        other.close()


@pytest.mark.e2e
def test_replayed_browser_submission_keeps_one_execution_and_outcome(page, ui_target):
    _, portal, loan = prepared_assessment(page, ui_target)
    sent = []
    page.on(
        "request",
        lambda request: (
            sent.append(request)
            if (request.method == "POST" and request.url.endswith("/submit-assessment"))
            else None
        ),
    )
    page.get_by_role("checkbox", name="I accept the demonstration application terms.").check()
    with page.expect_response(lambda reply: reply.url.endswith("/submit-assessment")) as submitted:
        page.get_by_role("button", name="Submit application", exact=True).click()
    assert submitted.value.status == 200
    details = ApplicationDetailsPage(page, portal.base_url)
    expect(details.outcome).to_have_text("Approved")
    assert len(sent) == 1
    original = sent[0]
    headers = original.all_headers()
    # Explicit allowlist excludes Cookie/Authorization; request context supplies its own cookie jar.
    replay_headers = {
        key: headers[key]
        for key in ("origin", "content-type", "if-match", "idempotency-key", "x-csrf-token")
    }
    replay = page.request.post(original.url, data=original.post_data, headers=replay_headers)
    assert replay.status == 200
    assert replay.json()["data"] == submitted.value.json()["data"]
    assert replay.headers["idempotent-replayed"] == "true"
    assert replay.headers["etag"] == submitted.value.headers["etag"]
    counts = ui_target.connection.execute(
        "SELECT (SELECT count(*) FROM decision_executions WHERE application_id=%s), "
        "(SELECT count(*) FROM loan_decisions WHERE application_id=%s)",
        (loan["id"], loan["id"]),
    ).fetchone()
    assert counts == (1, 1)
    details.navigate(loan["id"])
    expect(details.outcome).to_have_text("Approved")
