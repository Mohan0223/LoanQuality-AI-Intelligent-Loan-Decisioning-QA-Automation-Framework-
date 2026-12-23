"""Owned loan wizard, history and details interactions; outcomes stay in tests."""

import re

from playwright.sync_api import expect

from pages.base import BasePage


class LoanApplicationPage(BasePage):
    def create_application(self, product="Personal loan"):
        """Create a draft; product=None deliberately leaves product unselected."""
        self.open("/applications/new")
        expect(self.heading("Start an application")).to_be_visible()
        if product:
            self.page.get_by_label("Loan product", exact=True).select_option(label=product)
        with self.page.expect_response(
            lambda reply: reply.request.method == "POST" and reply.url.endswith("/api/v1/loans")
        ) as reply:
            self.page.get_by_role("button", name="Start application", exact=True).click()
        expect(self.page).to_have_url(re.compile(r"/applications/[^/]+/edit$"))
        expect(self.page.get_by_label("Date of birth", exact=True)).to_be_visible()
        return reply.value

    def enter_person(self, phone="SYN-PHONE-UI1"):
        """Fill a fixed synthetic adult profile and caller's unique synthetic phone."""
        for label, value in (
            ("Date of birth", "1995-03-10"),
            ("Employment months", "48"),
            ("Synthetic phone reference", phone),
            ("Synthetic address reference", "SYN-ADDR-UI1"),
        ):
            self.page.get_by_label(label, exact=True).fill(value)
        self.page.get_by_label("Employment type", exact=True).select_option("SALARIED")

    def enter_finances(self, income="60000.00"):
        """Income is a decimal string; other fields are declared synthetic inputs."""
        for label, value in (
            ("Monthly income (INR)", income),
            ("Existing monthly debt (INR)", "5000.00"),
            ("Monthly expenses (INR)", "15000.00"),
            ("Declared credit score", "700"),
        ):
            self.page.get_by_label(label, exact=True).fill(value)

    def continue_to(self, heading):
        """Save the current step and wait for the named next-step heading."""
        self.page.get_by_role("button", name="Save and continue", exact=True).click()
        expect(self.heading(heading)).to_be_visible()

    def save_draft(self):
        self.page.get_by_role("button", name="Save draft", exact=True).click()
        expect(self.page.get_by_role("status")).to_contain_text("Draft saved.")

    def enter_requirements(self, amount="100000.00", months="12"):
        for label, value in (
            ("Requested amount (INR)", amount),
            ("Tenure (months)", months),
            ("Loan purpose", "Synthetic browser assessment"),
        ):
            self.page.get_by_label(label, exact=True).fill(value)

    def submit_application(self):
        self.page.get_by_role(
            "checkbox", name="I accept the demonstration application terms."
        ).check()
        with self.page.expect_response(
            lambda reply: (
                reply.request.method == "POST" and reply.url.endswith("/submit-assessment")
            )
        ) as reply:
            self.page.get_by_role("button", name="Submit application", exact=True).click()
        return reply.value


class ApplicationDetailsPage(BasePage):
    def navigate(self, application_id):
        self.open(f"/applications/{application_id}")
        expect(self.heading("Application details")).to_be_visible()

    @property
    def outcome(self):
        return self.page.get_by_label("Assessment outcome", exact=True)


class ApplicationHistoryPage(BasePage):
    def search(self, *, reference="", status=""):
        """Search owned history using the supported reference/status controls."""
        self.open("/applications")
        self.page.get_by_label("Application reference", exact=True).fill(reference)
        if status:
            self.page.get_by_label("Application status", exact=True).select_option(status)
        self.page.get_by_role("button", name="Search applications", exact=True).click()

    def application_link(self, reference):
        return self.page.get_by_role("link", name=reference, exact=True)
