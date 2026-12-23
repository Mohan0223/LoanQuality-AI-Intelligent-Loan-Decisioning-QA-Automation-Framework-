"""Explicit opt-in fault injection; excluded from normal suite collection."""

import pytest
from playwright.sync_api import expect


@pytest.mark.ui
@pytest.mark.safe_artifacts
def test_intentional_public_diagnostic_failure(page, browser_settings):
    page.goto(browser_settings.ui_url + "/system-status")
    expect(page.get_by_role("status").filter(has_text="Connected")).to_be_visible()
    pytest.fail("INTENTIONAL_DIAGNOSTIC_PROBE: verifies nonzero exit and retained artifacts.")
