"""Synthetic evidence journeys through the real browser and guarded test API."""

from pathlib import Path

import pytest
from fixtures.artifacts import report_prefix
from fixtures.kyc import expiry, set_provider_scenario
from flows.applicant import check, open_case, upload_generated
from playwright.sync_api import expect

pytestmark = [pytest.mark.ui, pytest.mark.database, pytest.mark.regression]


def test_kyc_three_formats_private_download_and_cached_reentry(page, ui_target):
    _, _, loan = open_case(page, ui_target)
    artifacts = Path(__file__).resolve().parents[2] / "reports"
    phase = report_prefix()
    page.locator("#main-content").screenshot(path=str(artifacts / f"{phase}-kyc-empty.png"))
    identity_bytes = upload_generated(page, "SYNTHETIC_IDENTITY", "pdf")
    upload_generated(page, "ADDRESS_PROOF", "png")
    upload_generated(page, "INCOME_PROOF", "jpeg")
    result = check(page)
    assert result["case"]["status"] == "VERIFIED"
    expect(page.get_by_label("KYC status", exact=True)).to_have_text("Verified")
    with page.expect_download() as private:
        page.get_by_role("button", name="Download synthetic identity", exact=True).click()
    assert Path(private.value.path()).read_bytes() == identity_bytes
    # Keep the SPA/query cache alive, then change evidence in a separate API request.
    page.get_by_role("link", name="Back to application", exact=True).click()
    csrf = page.request.get("http://127.0.0.1:8001/api/v1/auth/csrf").json()["data"]["csrf_token"]
    withdrawn = page.request.post(
        f"http://127.0.0.1:8001/api/v1/loans/{loan['id']}/withdraw",
        data={"reason": "Synthetic cached KYC regression"},
        headers={"Origin": ui_target.base_url, "X-CSRF-Token": csrf, "If-Match": '"1"'},
    )
    assert withdrawn.status == 200
    page.get_by_role("link", name="Manage synthetic documents", exact=True).click()
    expect(
        page.get_by_text("Uploads are closed for this application.", exact=False)
    ).to_be_visible()
    expect(page.get_by_role("button", name="Upload document", exact=True)).to_be_disabled()
    assert result["case"]["assessment_available"] is False


def test_kyc_missing_and_expired_evidence_never_shows_verified(page, ui_target):
    open_case(page, ui_target)
    assert check(page)["case"]["status"] == "MANUAL_REVIEW"
    expect(page.get_by_label("KYC status", exact=True)).to_have_text("Manual review")
    for category in ("SYNTHETIC_IDENTITY", "ADDRESS_PROOF", "INCOME_PROOF"):
        upload_generated(page, category, expires=expiry(-1))
    assert check(page)["case"]["status"] == "EXPIRED"
    expect(page.get_by_label("KYC status", exact=True)).to_have_text("Expired")
    expect(
        page.get_by_role("button", name="Download synthetic identity", exact=True)
    ).to_be_disabled()


def test_kyc_provider_unavailable_history_and_explicit_new_retry(page, ui_target):
    account, _, loan = open_case(page, ui_target)
    for category in ("SYNTHETIC_IDENTITY", "ADDRESS_PROOF", "INCOME_PROOF"):
        upload_generated(page, category)
    set_provider_scenario(ui_target.connection, loan["id"], account.email, "HTTP_503")
    failed = check(page, expected=503)
    assert failed["verification"]["attempt_count"] == 3
    expect(page.get_by_label("KYC status", exact=True)).to_have_text("Service unavailable")
    expect(page.get_by_role("button", name="Retry verification", exact=True)).to_be_enabled()
    set_provider_scenario(ui_target.connection, loan["id"], account.email, "SUCCESS")
    recovered = check(page, retry=True)
    assert recovered["verification"]["id"] != failed["verification"]["id"]
    expect(page.get_by_label("KYC status", exact=True)).to_have_text("Verified")


def test_kyc_confirmed_upload_read_failure_requires_refresh_without_write_replay(page, ui_target):
    _, _, loan = open_case(page, ui_target)
    uploads = []
    page.on(
        "request",
        lambda request: (
            uploads.append(True)
            if request.method == "POST" and request.url.split("?")[0].endswith("/documents")
            else None
        ),
    )
    pattern = f"**/api/v1/kyc/{loan['id']}/status"
    page.route(
        pattern,
        lambda route: route.fulfill(
            status=503,
            json={
                "error": {"code": "storage_unavailable", "message": "Synthetic read outage"},
                "request_id": "synthetic-read-outage",
            },
        ),
    )
    upload_generated(page, "SYNTHETIC_IDENTITY", refresh_succeeds=False)
    expect(page.get_by_role("button", name="Retry upload", exact=True)).to_have_count(0)
    expect(page.get_by_role("button", name="Run mock verification", exact=True)).to_be_disabled()
    assert len(uploads) == 1
    page.unroute(pattern)
    page.get_by_role("button", name="Reload case", exact=True).click()
    expect(page.get_by_text("Case reloaded.", exact=False)).to_be_visible()
    expect(
        page.get_by_role("button", name="Download synthetic identity", exact=True)
    ).to_be_enabled()
    assert len(uploads) == 1
