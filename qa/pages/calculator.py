"""Calculator form interactions with decimal strings, without expected-value oracles."""

from pages.base import BasePage


class CalculatorPage(BasePage):
    def enter_scenario(self, principal="120000.00", rate="0.0000", months="12"):
        for label, value in (
            ("Principal (INR)", principal),
            ("Annual interest rate (%)", rate),
            ("Tenure (months)", months),
        ):
            self.page.get_by_label(label, exact=True).fill(value)

    def calculate(self, saved=False):
        suffix = "/calculation" if saved else "/api/v1/loans/calculate-emi"
        method = "GET" if saved else "POST"
        with self.page.expect_response(
            lambda reply: (
                reply.request.method == method and reply.url.split("?")[0].endswith(suffix)
            )
        ) as calculated:
            self.page.get_by_role(
                "button",
                name="Calculate saved application" if saved else "Calculate scenario",
                exact=True,
            ).click()
        return calculated.value
