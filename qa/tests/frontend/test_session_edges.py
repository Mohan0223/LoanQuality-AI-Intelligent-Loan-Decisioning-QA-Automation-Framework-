"""Real browser checks for shared-cookie and interrupted account operations."""

import re
import time

import pytest
from fixtures.accounts import NEW_PASSWORD, PASSWORD
from fixtures.browser import UI_ORIGIN as ORIGIN
from flows.applicant import expect_overview, verified_account
from pages.portal import fill_private
from playwright.sync_api import expect

pytestmark = [pytest.mark.ui, pytest.mark.database, pytest.mark.regression]
API_URL = "http://127.0.0.1:8001"


def test_temporary_session_service_outage_is_retryable_without_signing_out(page, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.sign_in(account, PASSWORD)
    expect_overview(page)
    portal.open("/profile")
    expect(page.get_by_label("Full name", exact=True)).to_have_value(account.full_name)
    refreshes = []
    page.on(
        "response",
        lambda reply: (
            refreshes.append(reply.status)
            if reply.request.method == "POST" and reply.url.endswith("/auth/refresh")
            else None
        ),
    )
    page.route(
        "**/api/v1/auth/me",
        lambda route: route.fulfill(
            status=503,
            json={
                "error": {"code": "storage_unavailable", "message": "Temporarily unavailable."},
                "request_id": "phase4-outage-test",
            },
        ),
    )
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(page.get_by_role("heading", name="Connection unavailable", exact=True)).to_be_visible()
    expect(page).to_have_url(re.compile(r"/profile$"))
    expect(page.get_by_role("button", name="Sign out", exact=True)).to_be_visible()
    assert refreshes == []
    page.unroute("**/api/v1/auth/me")
    page.get_by_role("button", name="Try again", exact=True).click()
    expect(page.get_by_label("Full name", exact=True)).to_have_value(account.full_name)
    assert refreshes == []
    # A document reload discards in-memory identity. Cookies still exist, so an
    # unavailable session check must remain retryable instead of confirming logout.
    page.route(
        "**/api/v1/auth/me",
        lambda route: route.fulfill(
            status=503,
            json={"error": {"code": "storage_unavailable", "message": "Unavailable."}},
        ),
    )
    page.reload()
    expect(page.get_by_role("heading", name="Connection unavailable", exact=True)).to_be_visible()
    expect(page).to_have_url(re.compile(r"/profile$"))
    page.unroute("**/api/v1/auth/me")
    page.get_by_role("button", name="Try again", exact=True).click()
    expect(page.get_by_label("Full name", exact=True)).to_have_value(account.full_name)
    assert refreshes == []


def _private_api_sign_in(context, account, password):
    """Share browser cookies without expanding credential payloads on a failure."""
    succeeded = False
    try:
        bootstrap = context.request.get(f"{API_URL}/api/v1/auth/csrf")
        if bootstrap.status == 200:
            reply = context.request.post(
                f"{API_URL}/api/v1/auth/login",
                headers={
                    "Origin": ORIGIN,
                    "X-CSRF-Token": bootstrap.json()["data"]["csrf_token"],
                },
                data={"email": account.email, "password": password},
            )
            succeeded = reply.status == 200
    except Exception:
        pass
    if not succeeded:
        pytest.fail(
            "The generated account could not start its shared-cookie session.", pytrace=False
        )


def test_wrong_current_password_does_not_expire_the_session(page, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.sign_in(account, PASSWORD)
    expect_overview(page)
    portal.open("/security")
    current = page.get_by_label("Current password", exact=True)
    fill_private(current, "Wrong!Synthetic-Password-73")
    fill_private(page.get_by_label("New password", exact=True), NEW_PASSWORD)
    fill_private(page.get_by_label("Confirm new password", exact=True), NEW_PASSWORD)
    with page.expect_response(
        lambda reply: reply.request.method == "PATCH" and reply.url.endswith("/auth/password")
    ) as rejected:
        page.get_by_role("button", name="Change password", exact=True).click()
    assert rejected.value.status == 401
    assert rejected.value.json()["error"]["code"] == "invalid_credentials"
    expect(page.get_by_role("alert")).to_contain_text(
        re.compile("current password.*incorrect", re.I)
    )
    expect(page).to_have_url(re.compile(r"/security$"))
    expect(page.get_by_role("button", name="Sign out", exact=True)).to_be_visible()
    fill_private(current, PASSWORD)
    with page.expect_response(
        lambda reply: reply.request.method == "PATCH" and reply.url.endswith("/auth/password")
    ) as changed:
        page.get_by_role("button", name="Change password", exact=True).click()
    assert changed.value.status == 204
    expect(page).to_have_url(re.compile(r"/sign-in$"))


def test_committed_profile_write_is_not_replayed_when_its_response_is_lost(page, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.sign_in(account, PASSWORD)
    expect_overview(page)
    portal.open("/profile")
    attempts = []

    def lose_response(route):
        if route.request.method != "PATCH":
            route.continue_()
            return
        reply = route.fetch()
        attempts.append(reply.status)
        route.abort("failed")

    page.route("**/api/v1/users/*", lose_response)
    updated = account.full_name + " interrupted"
    page.get_by_label("Full name", exact=True).fill(updated)
    page.get_by_role("button", name="Save changes", exact=True).click()
    expect(page.get_by_role("alert")).to_contain_text(re.compile("connect|reach|try again", re.I))
    expect(page.get_by_role("button", name="Save changes", exact=True)).to_be_enabled()
    assert attempts == [200]
    stored = ui_target.connection.execute(
        "SELECT full_name FROM users WHERE email = %s", (account.email,)
    ).fetchone()
    assert stored is not None and stored[0] == updated
    effects = ui_target.connection.execute(
        "SELECT count(*) FROM audit_logs WHERE event_name = 'user.profile_updated' "
        "AND target_id = (SELECT id FROM users WHERE email = %s)",
        (account.email,),
    ).fetchone()
    assert effects is not None and effects[0] == 1


def test_two_tabs_refresh_one_shared_session_without_replay(page, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.sign_in(account, PASSWORD)
    expect_overview(page)
    other = page.context.new_page()
    other.set_default_timeout(8000)
    waiting = []
    released = False
    route_installed = False
    listener_installed = False
    try:
        other.goto(ui_target.base_url + "/overview")
        expect_overview(other)
        page.context.clear_cookies(name="lqa_access")
        refreshes = []
        seen = set()

        def synchronize_initial_rejections(route):
            nonlocal released
            if released:
                route.continue_()
                return
            reply = route.fetch()
            # Sync Playwright can dispatch another routing callback while fetch
            # waits. That callback may already have released the barrier.
            if released or reply.status != 401:
                route.fulfill(response=reply)
                return
            waiting.append((route, reply))
            seen.add(route.request.frame.page)
            if len(seen) >= 2:
                released = True
                pending = waiting.copy()
                waiting.clear()
                for held, response in pending:
                    held.fulfill(response=response)

        def record_refresh(reply):
            if reply.request.method == "POST" and reply.url.endswith("/auth/refresh"):
                refreshes.append(reply.status)

        page.context.route("**/api/v1/auth/me", synchronize_initial_rejections)
        route_installed = True
        page.context.on("response", record_refresh)
        listener_installed = True
        page.reload(wait_until="commit")
        other.reload(wait_until="commit")
        expect_overview(page)
        expect_overview(other)
        assert released
        assert refreshes == [200]
        page.context.unroute("**/api/v1/auth/me", synchronize_initial_rejections)
        route_installed = False
        page.reload()
        other.reload()
        expect_overview(page)
        expect_overview(other)
        assert refreshes == [200]
    finally:
        released = True
        if route_installed:
            page.context.unroute("**/api/v1/auth/me", synchronize_initial_rejections)
        if listener_installed:
            page.context.remove_listener("response", record_refresh)
        pending = waiting.copy()
        waiting.clear()
        for held, response in pending:
            held.fulfill(response=response)
        other.close()


def test_old_profile_response_cannot_restore_a_previous_account_identity(page, ui_target):
    account, portal = verified_account(page, ui_target)
    portal.sign_in(account, PASSWORD)
    expect_overview(page)
    other = page.context.new_page()
    other.set_default_timeout(8000)
    held = []
    try:
        replacement, _ = verified_account(other, ui_target)
        portal.open("/profile")

        def hold_committed_profile(route):
            if route.request.method != "PATCH":
                route.continue_()
                return
            reply = route.fetch()
            if reply.status != 200:
                route.fulfill(response=reply)
                return
            held.append((route, reply))

        page.route("**/api/v1/users/*", hold_committed_profile)
        page.get_by_label("Full name", exact=True).fill(account.full_name + " delayed")
        page.get_by_role("button", name="Save changes", exact=True).click()
        deadline = time.monotonic() + 8
        while not held and time.monotonic() < deadline:
            page.wait_for_timeout(20)
        assert len(held) == 1

        # A separate browser API client can change shared cookies without taking
        # this application's Web Lock. This models an external session change.
        _private_api_sign_in(page.context, replacement, PASSWORD)
        other.evaluate("""() => {
            const channel = new BroadcastChannel('loanquality-session');
            channel.postMessage({type: 'changed'});
            channel.close();
        }""")
        name = page.get_by_label("Full name", exact=True)
        expect(name).to_have_value(replacement.full_name)
        with page.expect_response(
            lambda reply: reply.request.method == "PATCH" and "/api/v1/users/" in reply.url
        ) as completed:
            route, reply = held.pop()
            route.fulfill(response=reply)
        completed.value.finished()
        page.evaluate(
            """() => new Promise(resolve =>
                requestAnimationFrame(() => requestAnimationFrame(resolve)))"""
        )
        expect(name).to_have_value(replacement.full_name)
        expect(page.get_by_label("Email address", exact=True)).to_have_value(replacement.email)
    finally:
        for route, reply in held:
            route.fulfill(response=reply)
        other.close()
