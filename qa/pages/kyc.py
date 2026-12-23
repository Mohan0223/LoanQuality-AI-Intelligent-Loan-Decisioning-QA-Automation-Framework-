"""Generated synthetic evidence controls; no backend/application imports."""

from pathlib import Path

from pages.base import BasePage


class KYCPage(BasePage):
    def navigate(self, application_id):
        self.open(f"/applications/{application_id}/kyc")

    @property
    def status(self):
        return self.page.get_by_label("KYC status", exact=True)

    def upload_document(self, category, format="pdf", expires=None):
        """Download and upload the unchanged template; return (HTTP response, bytes)."""
        self.page.get_by_label("Document category", exact=True).select_option(category)
        self.page.get_by_label("File format", exact=True).select_option(format)
        if expires:
            self.page.get_by_label("Document expires on", exact=True).fill(expires)
        with self.page.expect_download() as downloaded:
            self.page.get_by_role("button", name="Download synthetic template", exact=True).click()
        download = downloaded.value
        content = Path(download.path()).read_bytes()
        self.page.get_by_label("Generated synthetic document", exact=True).set_input_files(
            {
                "name": download.suggested_filename,
                "mimeType": {"pdf": "application/pdf", "png": "image/png", "jpeg": "image/jpeg"}[
                    format
                ],
                "buffer": content,
            }
        )
        with self.page.expect_response(
            lambda reply: (
                reply.request.method == "POST" and reply.url.split("?")[0].endswith("/documents")
            )
        ) as uploaded:
            self.page.get_by_role("button", name="Upload document", exact=True).click()
        return uploaded.value, content

    def verify(self, retry=False):
        suffix = "/retry" if retry else "/verify"
        with self.page.expect_response(
            lambda reply: reply.request.method == "POST" and reply.url.endswith(suffix)
        ) as checked:
            self.page.get_by_role(
                "button",
                name="Retry verification" if retry else "Run mock verification",
                exact=True,
            ).click()
        return checked.value
