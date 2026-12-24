"""Administrative choices by visible case/staff labels, without internal-ID entry."""

from playwright.sync_api import expect

from pages.base import BasePage


class ReviewAdministrationPage(BasePage):
    def configure(self, number):
        self.open("/review-assignments")
        self.page.get_by_role("button", name=f"Configure {number}", exact=True).click()
        expect(self.page.get_by_label("Eligible reviewer", exact=True)).to_be_visible()

    def assign(self, officer):
        self.page.get_by_label("Eligible reviewer", exact=True).select_option(
            label=f"{officer.full_name} · {officer.email}"
        )
        self.page.get_by_role(
            "checkbox",
            name="I confirm this assignment or replacement and revocation "
            "of prior override grants.",
        ).check()
        with self.page.expect_response(
            lambda reply: reply.request.method == "PUT" and reply.url.endswith("/assignment")
        ) as result:
            self.page.get_by_role("button", name="Assign reviewer", exact=True).click()
        return result.value

    def grant(self, hours="1"):
        self.page.get_by_label("Grant duration (hours)", exact=True).fill(hours)
        self.page.get_by_role(
            "checkbox",
            name="I confirm scoped final-decision authority for the current assigned reviewer.",
        ).check()
        with self.page.expect_response(
            lambda reply: reply.request.method == "POST" and reply.url.endswith("/override-grants")
        ) as result:
            self.page.get_by_role("button", name="Grant override authority", exact=True).click()
        return result.value

    def revoke(self):
        self.page.get_by_role(
            "checkbox", name="I confirm revocation of the displayed override grant."
        ).check()
        with self.page.expect_response(
            lambda reply: reply.request.method == "POST" and reply.url.endswith("/revoke")
        ) as result:
            self.page.get_by_role("button", name="Revoke displayed grant", exact=True).click()
        return result.value
