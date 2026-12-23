"""Public readiness smoke with configured browsers and restricted diagnostics."""

import os
import re

import pytest
from playwright.sync_api import expect


@pytest.mark.safe_artifacts
@pytest.mark.smoke
@pytest.mark.ui
def test_frontend_displays_real_backend_and_database_connection(page):
    page.goto(os.environ.get("PLAYWRIGHT_BASE_URL", "http://127.0.0.1:5173") + "/system-status")
    expect(page).to_have_title(re.compile("LoanQuality AI"))
    expect(page.get_by_role("status").filter(has_text="Connected")).to_be_visible()
    expect(page.get_by_text("0.1.0", exact=True)).to_be_visible()
    page.get_by_role("button", name="Check connection").click()
    expect(page.get_by_role("button", name="Check connection")).to_be_enabled()
    expect(page.get_by_role("status").filter(has_text="Connected")).to_be_visible()


@pytest.mark.safe_artifacts
@pytest.mark.smoke
@pytest.mark.ui
def test_frontend_shows_actionable_error_when_readiness_fails(page):
    page.route(
        "**/health/ready",
        lambda route: route.fulfill(
            status=503,
            json={"error": {"code": "DATABASE_UNAVAILABLE", "message": "Not ready."}},
        ),
    )
    page.goto(os.environ.get("PLAYWRIGHT_BASE_URL", "http://127.0.0.1:5173") + "/system-status")
    expect(page.get_by_role("status").filter(has_text="Needs attention")).to_be_visible()
    expect(page.get_by_role("alert")).to_contain_text("Start the local database and backend")
