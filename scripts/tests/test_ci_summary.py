"""Prevent false CI green and leaking private failure evidence in uploaded metadata."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from export_ci_summary import REPORTS, summarize, summarize_report  # noqa: E402

PASS = (
    '<testsuites><testsuite tests="1" failures="0" errors="0" skipped="0">'
    '<testcase name="PRIVATE"/></testsuite></testsuites>'
)


class CISummaryTests(unittest.TestCase):
    def test_metadata_contains_no_case_names(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.xml"
            path.write_text(PASS)
            report = summarize_report(path)
            self.assertTrue(report["passed"])
            self.assertNotIn("PRIVATE", json.dumps(report))

    def test_missing_report_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertFalse(summarize_report(Path(directory) / "missing.xml")["passed"])

    def test_hidden_failure_cannot_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.xml"
            path.write_text(
                PASS.replace("/>", "><failure>PRIVATE-CREDENTIAL</failure></testcase>", 1)
            )
            report = summarize_report(path)
            self.assertFalse(report["passed"])
            self.assertNotIn("PRIVATE", json.dumps(report))

    def test_required_skip_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.xml"
            path.write_text(
                PASS.replace('skipped="0"', 'skipped="1"').replace(
                    "/>", "><skipped/></testcase>", 1
                )
            )
            self.assertFalse(summarize_report(path)["passed"])

    def test_failed_job_cannot_be_made_green_by_reports(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for relative in REPORTS.values():
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(PASS)
            self.assertFalse(summarize(root, "failure")["passed"])
            self.assertTrue(summarize(root, "success")["passed"])

    def test_empty_execution_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.xml"
            path.write_text('<testsuite tests="0" failures="0" errors="0" skipped="0"/>')
            self.assertFalse(summarize_report(path)["passed"])

    def test_orphan_case_cannot_hide_a_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.xml"
            path.write_text(
                PASS.replace(
                    "</testsuites>",
                    "<testcase><failure>PRIVATE</failure></testcase></testsuites>",
                )
            )
            self.assertFalse(summarize_report(path)["passed"])


if __name__ == "__main__":
    unittest.main()
