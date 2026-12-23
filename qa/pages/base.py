"""Shared navigation and semantic page-state locators."""


class BasePage:
    def __init__(self, page, base_url):
        self.page = page
        self.base_url = base_url.rstrip("/")

    def open(self, path):
        """Navigate to an application-relative path on the configured UI origin."""
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("A page path must be relative to the configured origin.")
        self.page.goto(self.base_url + path)

    def heading(self, name):
        return self.page.get_by_role("heading", name=name, exact=True)
