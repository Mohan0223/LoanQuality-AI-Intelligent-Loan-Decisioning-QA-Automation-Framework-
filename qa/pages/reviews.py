"""Semantic review actions; tests retain independent status and privacy assertions."""

from playwright.sync_api import expect

from pages.base import BasePage


class ReviewPage(BasePage):
    def navigate(self, application):
        self.open(f"/reviews/{application}")
        expect(self.page.get_by_role("heading", name="Review details", exact=True)).to_be_visible()

    def record_event(self, kind, text):
        self.page.get_by_label("Event type", exact=True).select_option(kind)
        self.page.get_by_label("Internal note", exact=True).fill(text)
        if kind == "RECOMMENDATION":
            self.page.get_by_label("Recommended outcome", exact=True).select_option("REJECTED")
        with self.page.expect_response(
            lambda reply: reply.request.method == "POST" and reply.url.endswith("/events")
        ) as reply:
            self.page.get_by_role("button", name="Record private event", exact=True).click()
        return reply.value

    def resolve(self, outcome, reason):
        self.page.get_by_label("Final outcome", exact=True).select_option(outcome)
        self.page.get_by_label("Internal resolution reason", exact=True).fill(reason)
        self.page.get_by_role(
            "checkbox", name="I confirm this synthetic final decision and its reason."
        ).check()
        with self.page.expect_response(
            lambda reply: reply.request.method == "POST" and reply.url.endswith("/resolve")
        ) as reply:
            self.page.get_by_role("button", name="Record final decision", exact=True).click()
        return reply.value
