"""Real account-page journeys; no backend imports or fabricated loan outcomes."""

import re
from pathlib import Path

import pytest
from fixtures.accounts import NEW_PASSWORD, PASSWORD
from fixtures.artifacts import report_prefix
from flows.applicant import expect_overview, verified_account
from pages.portal import Portal, fill_private
from playwright.sync_api import expect

pytestmark = [pytest.mark.ui, pytest.mark.database, pytest.mark.regression]


def test_public_routes_and_not_found_recovery(page, ui_target):
    portal = Portal(page, ui_target.base_url)
    portal.open("/sign-in")
    expect(portal.heading("Welcome back")).to_be_visible()
    artifacts = Path(__file__).resolve().parents[2] / "reports"
    phase = report_prefix()
    page.set_viewport_size({"width": 1280, "height": 900})
    page.screenshot(path=str(artifacts / f"{phase}-sign-in.png"), full_page=True)
    skip = page.get_by_role("link", name="Skip to content", exact=True)
    skip.focus()
    expect(skip).to_be_visible()
    page.keyboard.press("Enter")
    expect(page.locator("#main-content")).to_be_focused()
    page.get_by_role("link", name=re.compile(r"^Create (an )?account$", re.I)).click()
    expect(portal.heading("Create your account")).to_be_visible()
    portal.open("/design-system")
    expect(
        page.get_by_role("heading", name=re.compile("components|design system", re.I)).first
    ).to_be_visible()
    page.screenshot(path=str(artifacts / f"{phase}-components.png"), full_page=True)
    page.set_viewport_size({"width": 390, "height": 844})
    portal.open("/sign-in")
    expect(portal.heading("Welcome back")).to_be_visible()
    page.screenshot(path=str(artifacts / f"{phase}-mobile.png"), full_page=True)
    portal.open("/this-page-does-not-exist")
    expect(page.get_by_role("heading", name=re.compile("not found", re.I))).to_be_visible()


def test_invalid_registration_is_blocked_before_api_submission(page, ui_target):
    account = ui_target.new_account()
    portal = Portal(page, ui_target.base_url)
    portal.open("/register")
    registrations = []
    page.on(
        "request",
        lambda request: (
            registrations.append(True)
            if request.method == "POST" and request.url.endswith("/auth/register")
            else None
        ),
    )
    page.get_by_label("Full name", exact=True).fill(account.full_name)
    email = page.get_by_label("Email address", exact=True)
    email.fill("invalid-email")
    fill_private(page.get_by_label("Password", exact=True), "short")
    fill_private(page.get_by_label("Confirm password", exact=True), "mismatch")
    page.get_by_role("button", name="Create account", exact=True).click()
    invalid = email.get_attribute("aria-invalid") == "true" or not email.evaluate(
        "element => element.validity.valid"
    )
    assert invalid
    assert not registrations
    row = ui_target.connection.execute(
        "SELECT id FROM users WHERE email = %s", (account.email,)
    ).fetchone()
    assert row is None
    email.fill(account.email)
    fill_private(page.get_by_label("Password", exact=True), PASSWORD)
    fill_private(page.get_by_label("Confirm password", exact=True), "Different!Synthetic-65")
    page.get_by_role("checkbox").check()
    page.get_by_role("button", name="Create account", exact=True).click()
    expect(page.get_by_role("alert")).to_have_text("Passwords must match.")
    assert not registrations


def test_register_verify_profile_password_change_and_logout(page, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.sign_in(account, PASSWORD)
    expect_overview(page)
    portal.open("/profile")
    updated_name = account.full_name + " updated"
    page.get_by_label("Full name", exact=True).fill(updated_name)
    page.get_by_role("button", name="Save changes", exact=True).click()
    expect(page.get_by_role("status")).to_contain_text(re.compile("saved|updated", re.I))
    page.reload()
    expect(page.get_by_label("Full name", exact=True)).to_have_value(updated_name)
    portal.open("/security")
    fill_private(page.get_by_label("Current password", exact=True), PASSWORD)
    fill_private(page.get_by_label("New password", exact=True), NEW_PASSWORD)
    fill_private(page.get_by_label("Confirm new password", exact=True), NEW_PASSWORD)
    page.get_by_role("button", name="Change password", exact=True).click()
    expect(page).to_have_url(re.compile(r"/sign-in(?:\?|$)"))
    portal.sign_in(account, NEW_PASSWORD, open_page=False)
    expect(page).to_have_url(re.compile(r"/(overview|security)$"))
    portal.sign_out()
    portal.open("/profile")
    expect(page).to_have_url(re.compile(r"/sign-in(?:\?|$)"))


def test_forgot_and_reset_password_through_local_mail(page, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.open("/forgot-password")
    page.get_by_label("Email address", exact=True).fill(account.email)
    page.get_by_role("button", name=re.compile("send reset|request.*reset", re.I)).click()
    expect(page.get_by_role("status")).to_contain_text(re.compile("eligible|email|sent", re.I))
    token = ui_target.token(account, "RESET_PASSWORD")
    portal.open("/reset-password")
    fill_private(page.get_by_label("Reset token", exact=True), token)
    fill_private(page.get_by_label("New password", exact=True), NEW_PASSWORD)
    fill_private(page.get_by_label("Confirm new password", exact=True), NEW_PASSWORD)
    page.get_by_role("button", name="Reset password", exact=True).click()
    expect(page).to_have_url(re.compile(r"/sign-in(?:\?|$)"))
    portal.sign_in(account, PASSWORD, open_page=False)
    expect(page.get_by_role("alert")).to_be_visible()
    portal.sign_in(account, NEW_PASSWORD, open_page=False)
    expect_overview(page)


def test_protected_route_returns_to_requested_profile(page, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.open("/profile")
    expect(page).to_have_url(re.compile(r"/sign-in(?:\?|$)"))
    portal.sign_in(account, PASSWORD, open_page=False)
    expect(page).to_have_url(re.compile(r"/profile$"))
    expect(page.get_by_label("Full name", exact=True)).to_have_value(account.full_name)


def test_external_return_target_stays_inside_portal(page, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.open("/sign-in?next=https%3A%2F%2Fforeign.example.test%2F")
    portal.sign_in(account, PASSWORD, open_page=False)
    expect_overview(page)
    assert page.url.startswith(ui_target.base_url + "/")


@pytest.mark.parametrize("width", [360, 390])
def test_mobile_navigation_escape_and_small_screen_layout(page, ui_target, width):
    account, portal = verified_account(page, ui_target)
    portal.sign_in(account, PASSWORD)
    expect_overview(page)
    page.set_viewport_size({"width": width, "height": 844})
    toggle = page.get_by_role("button", name=re.compile("open navigation|navigation menu", re.I))
    toggle.click()
    expect(toggle).to_have_attribute("aria-expanded", "true")
    page.keyboard.press("Escape")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(toggle).to_be_focused()
    toggle.click()
    page.get_by_role("link", name="Profile", exact=True).click()
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(page.get_by_label("Full name", exact=True)).to_be_visible()
    fits_viewport = page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    assert fits_viewport


def test_login_network_failure_has_safe_actionable_feedback(page, ui_target):
    account = ui_target.new_account()
    portal = Portal(page, ui_target.base_url)
    portal.open("/sign-in")
    page.route("**/api/v1/auth/login", lambda route: route.abort("failed"))
    portal.sign_in(account, PASSWORD, open_page=False)
    expect(page.get_by_role("alert")).to_contain_text(
        re.compile("connect|reach|unavailable|try again", re.I)
    )
    expect(page.get_by_role("button", name="Sign in", exact=True)).to_be_enabled()
    private_absent = PASSWORD not in page.locator("body").inner_text()
    assert private_absent


def test_login_rate_limit_displays_retry_guidance(page, ui_target):
    account = ui_target.new_account()
    portal = Portal(page, ui_target.base_url)
    portal.open("/sign-in")
    statuses = []
    for _ in range(6):
        with page.expect_response(
            lambda reply: reply.request.method == "POST" and reply.url.endswith("/auth/login")
        ) as result:
            portal.sign_in(account, PASSWORD, open_page=False)
        statuses.append(result.value.status)
        expect(page.get_by_role("button", name="Sign in", exact=True)).to_be_enabled()
    assert statuses == [401, 401, 401, 401, 401, 429]
    expect(page.get_by_role("alert")).to_contain_text(re.compile("Too many attempts.*minute", re.I))


def test_missing_access_cookie_refreshes_without_persistent_browser_tokens(page, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.sign_in(account, PASSWORD)
    expect_overview(page)
    page.context.clear_cookies(name="lqa_access")
    refreshed = []
    page.on(
        "response",
        lambda response: (
            refreshed.append(response.status)
            if response.request.method == "POST" and response.url.endswith("/auth/refresh")
            else None
        ),
    )
    page.reload()
    expect_overview(page)
    assert refreshed == [200]
    metadata = {
        cookie["name"]: {key: value for key, value in cookie.items() if key != "value"}
        for cookie in page.context.cookies()
    }
    assert metadata["lqa_access"]["httpOnly"]
    assert metadata["lqa_refresh"]["httpOnly"]
    storage_is_empty = page.evaluate("localStorage.length === 0 && sessionStorage.length === 0")
    assert storage_is_empty


def test_applicant_cannot_enter_administrator_user_route(page, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.sign_in(account, PASSWORD)
    expect_overview(page)
    expect(page.get_by_role("link", name="Users", exact=True)).to_have_count(0)
    portal.open("/users")
    expect(
        page.get_by_text(
            re.compile(
                "not permitted|access denied|access restricted|administrator|permission", re.I
            )
        ).first
    ).to_be_visible()


def test_administrator_changes_roles_status_and_revokes_target_session(page, browser, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.sign_in(account, PASSWORD)
    expect_overview(page)
    context = browser.new_context(viewport={"width": 1440, "height": 1000})
    administrator_page = context.new_page()
    administrator_page.set_default_timeout(8000)
    try:
        administrator, admin_portal = verified_account(administrator_page, ui_target)
        ui_target.promote_owned_account(administrator)
        admin_portal.sign_in(administrator, PASSWORD)
        expect_overview(administrator_page)
        administrator_page.get_by_role("link", name="Users", exact=True).click()
        expect(administrator_page.get_by_role("heading", name="Users", exact=True)).to_be_visible()
        row = administrator_page.get_by_role("row").filter(
            has=administrator_page.get_by_text(account.email, exact=True)
        )
        expect(row).to_be_visible()
        administrator_page.get_by_role(
            "button", name=f"Deactivate {account.email}", exact=True
        ).click()
        expect(row.get_by_text("Inactive", exact=True)).to_be_visible()
        page.reload()
        expect(page).to_have_url(re.compile(r"/sign-in(?:\?|$)"))
        administrator_page.get_by_role(
            "button", name=f"Activate {account.email}", exact=True
        ).click()
        expect(row.get_by_text("Active", exact=True)).to_be_visible()
        administrator_page.get_by_role(
            "button", name=f"Edit roles for {account.email}", exact=True
        ).click()
        administrator_page.get_by_role("checkbox", name="Applicant", exact=True).uncheck()
        administrator_page.get_by_role("checkbox", name=re.compile(r"^QA engineer$", re.I)).check()
        administrator_page.get_by_role("button", name="Save roles", exact=True).click()
        expect(row.get_by_text(re.compile(r"^QA engineer$", re.I))).to_be_visible()
        portal.sign_in(account, PASSWORD, open_page=False)
        expect_overview(page)
        expect(page.get_by_text(re.compile(r"^QA engineer$", re.I)).first).to_be_visible()
        portal.open("/profile")
        expect(page.get_by_label("Full name", exact=True)).to_have_attribute("readonly", "")
        expect(page.get_by_role("button", name="Save changes", exact=True)).to_have_count(0)
    finally:
        context.close()
