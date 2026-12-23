"""The browser runner must not turn missing/skipped/contradictory evidence green."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run_frontend_tests import junit_is_green  # noqa: E402


class BrowserGateTests(unittest.TestCase):
    def check(self, body):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.xml"
            path.write_text(body, encoding="utf-8")
            return junit_is_green(path)

    def test_passing_actual_case(self):
        self.assertTrue(
            self.check(
                '<testsuites><testsuite tests="1" failures="0" errors="0" skipped="0">'
                '<testcase name="actual"/></testsuite></testsuites>'
            )
        )

    def test_empty_suite(self):
        self.assertFalse(self.check('<testsuite tests="0" failures="0" errors="0" skipped="0"/>'))

    def test_skipped_required_case(self):
        self.assertFalse(
            self.check(
                '<testsuite tests="1" failures="0" errors="0" skipped="1">'
                "<testcase><skipped/></testcase></testsuite>"
            )
        )

    def test_hidden_failure_under_zero_counter(self):
        self.assertFalse(
            self.check(
                '<testsuite tests="1" failures="0" errors="0" skipped="0">'
                "<testcase><failure/></testcase></testsuite>"
            )
        )

    def test_claimed_case_without_execution(self):
        self.assertFalse(
            self.check(
                '<testsuite tests="2" failures="0" errors="0" skipped="0"><testcase/></testsuite>'
            )
        )

    def test_malformed_report(self):
        self.assertFalse(self.check("<testsuite"))

    def test_missing_report(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertFalse(junit_is_green(Path(directory) / "missing.xml"))


if __name__ == "__main__":
    unittest.main()
