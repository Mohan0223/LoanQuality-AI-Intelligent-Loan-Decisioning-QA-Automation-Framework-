"""Real application submission exposes synthetic outcomes and durable failure status."""

from pathlib import Path

import pytest
from fixtures.artifacts import report_prefix
from flows.applicant import (
    prepared_assessment,
)
from playwright.sync_api import expect

pytestmark = [pytest.mark.ui, pytest.mark.database, pytest.mark.regression, pytest.mark.e2e]


@pytest.mark.parametrize(
    ("score", "scenario", "expected", "status"),
    [
        (760, "SUCCESS", "Approved", 200),
        (599, "SUCCESS", "Rejected", 200),
        (700, "SUCCESS", "Manual review", 200),
        (760, "HTTP_503", None, 503),
    ],
)
def test_submission_displays_real_assessment_or_recorded_technical_failure(
    page, ui_target, score, scenario, expected, status
):
    _, portal, loan = prepared_assessment(page, ui_target, score, scenario)
    page.get_by_role("checkbox", name="I accept the demonstration application terms.").check()
    with page.expect_response(lambda reply: reply.url.endswith("/submit-assessment")) as submitted:
        page.get_by_role("button", name="Submit application", exact=True).click()
    assert submitted.value.status == status
    expect(page.get_by_role("heading", name="Application details", exact=True)).to_be_visible()
    if expected:
        expect(page.get_by_label("Assessment outcome", exact=True)).to_have_text(expected)
        expect(page.get_by_role("button", name="Withdraw application", exact=True)).to_have_count(
            1 if expected == "Manual review" else 0
        )
        expect(page.get_by_label("Assessed projected DTI", exact=True)).to_be_visible()
        if expected == "Approved":
            artifacts = Path(__file__).resolve().parents[2] / "reports"
            page.locator("#main-content").screenshot(
                path=str(artifacts / f"{report_prefix()}-assessment-approved.png")
            )
    else:
        expect(
            page.get_by_text("The mock assessment could not complete.", exact=False)
        ).to_be_visible()
        expect(page.get_by_label("Assessment outcome", exact=True)).to_have_count(0)
        expect(page.get_by_role("button", name="Retry submission", exact=True)).to_have_count(0)
    page.reload()
    expect(page.get_by_role("heading", name="Application details", exact=True)).to_be_visible()
    portal.open("/applications")
    page.get_by_label("Application status", exact=True).select_option(
        expected.upper().replace(" ", "_") if expected else "PROCESSING_ERROR"
    )
    page.get_by_role("button", name="Search applications", exact=True).click()
    expect(page.get_by_role("link", name=loan["application_number"], exact=True)).to_be_visible()
