"""Account page actions; private field failures omit sensitive Playwright call logs."""

import re

import pytest
from playwright.sync_api import expect

from pages.base import BasePage


def fill_private(locator, value):
    """Do not export Playwright fill call logs containing a private value on failure."""
    filled = False
    try:
        locator.fill(value)
        filled = True
    except Exception:
        pass
    if not filled:
        pytest.fail("A private form field could not be filled.", pytrace=False)


class Portal(BasePage):
    def register(self, account, password):
        self.open("/register")
        self.page.get_by_label("Full name", exact=True).fill(account.full_name)
        self.page.get_by_label("Email address", exact=True).fill(account.email)
        fill_private(self.page.get_by_label("Password", exact=True), password)
        fill_private(self.page.get_by_label("Confirm password", exact=True), password)
        self.page.get_by_role("checkbox").check()
        with self.page.expect_response(
            lambda reply: reply.request.method == "POST" and reply.url.endswith("/auth/register")
        ) as registration:
            self.page.get_by_role("button", name="Create account", exact=True).click()
        assert registration.value.status == 201

    def verify(self, token):
        self.open("/verify-email")
        fill_private(self.page.get_by_label("Verification token", exact=True), token)
        with self.page.expect_response(
            lambda reply: (
                reply.request.method == "POST" and reply.url.endswith("/auth/verify-email")
            )
        ) as verification:
            self.page.get_by_role("button", name="Verify email", exact=True).click()
        assert verification.value.status == 200

    def sign_in(self, account, password, *, open_page=True):
        if open_page:
            self.open("/sign-in")
        self.page.get_by_label("Email address", exact=True).fill(account.email)
        fill_private(self.page.get_by_label("Password", exact=True), password)
        self.page.get_by_role("button", name="Sign in", exact=True).click()

    def sign_out(self):
        self.page.get_by_role("button", name="Sign out", exact=True).click()
        expect(self.page).to_have_url(re.compile(r"/sign-in(?:\?|$)"))
