"""Reject misleading manual execution evidence and unsafe spreadsheet inputs."""

import csv
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_manual_workbooks as builder  # noqa: E402


class EvidenceValidationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.data = self.root / "documentation/testing/manual"
        shutil.copytree(builder.DATA, self.data, ignore=shutil.ignore_patterns("*.xlsx"))
        rtm = self.root / "documentation/rtm"
        rtm.mkdir(parents=True)
        shutil.copyfile(
            builder.ROOT / "documentation/rtm/requirements-traceability.csv",
            rtm / "requirements-traceability.csv",
        )
        patched = patch.multiple(builder, ROOT=self.root, DATA=self.data)
        patched.start()
        self.addCleanup(patched.stop)

    def change(self, file, mutate):
        path = self.data / file
        fields, rows = builder.read_csv(path)
        mutate(rows)
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    def test_unexecuted_catalog_is_valid(self):
        tables = builder.validate()
        self.assertTrue(all(row["Status"] == "NOT_RUN" for row in tables["test-cases"][1]))
        self.assertFalse(tables["execution-log"][1])

    def test_not_run_cannot_contain_actual_result(self):
        self.change("test-cases.csv", lambda rows: rows[0].update({"Actual Result": "Passed"}))
        with self.assertRaisesRegex(ValueError, "Unexecuted"):
            builder.validate()

    def test_pass_requires_evidence(self):
        self.change("test-cases.csv", lambda rows: rows[0].update(Status="PASS"))
        with self.assertRaisesRegex(ValueError, "lacks evidence"):
            builder.validate()

    def test_pass_cannot_be_inferred_without_human_execution(self):
        self.change(
            "test-cases.csv",
            lambda rows: rows[0].update(
                {
                    "Status": "PASS",
                    "Actual Result": "Observed",
                    "Execution Date": "2026-12-16",
                    "Evidence Reference": "agent-journal.json",
                }
            ),
        )
        with self.assertRaisesRegex(ValueError, "no matching human"):
            builder.validate()

    def test_duplicate_case_is_rejected(self):
        self.change("test-cases.csv", lambda rows: rows.append(dict(rows[0])))
        with self.assertRaisesRegex(ValueError, "Duplicate case"):
            builder.validate()

    def test_undefined_requirement_is_rejected(self):
        self.change("test-cases.csv", lambda rows: rows[0].update({"Requirement ID": "UNKNOWN"}))
        with self.assertRaisesRegex(ValueError, "Unknown requirement"):
            builder.validate()

    def test_csv_formula_payload_is_rejected(self):
        self.change("test-cases.csv", lambda rows: rows[0].update({"Comments": " =HYPERLINK(1)"}))
        with self.assertRaisesRegex(ValueError, "Unsafe spreadsheet"):
            builder.validate()

    def test_unknown_defect_is_rejected(self):
        self.change(
            "test-cases.csv", lambda rows: rows[0].update({"Defect Reference": "BUG-MISSING"})
        )
        with self.assertRaisesRegex(ValueError, "Unknown defect"):
            builder.validate()

    def test_agent_session_cannot_enter_human_execution_log(self):
        case_id = builder.read_csv(self.data / "test-cases.csv")[1][0]["Test Case ID"]
        self.change(
            "execution-log.csv",
            lambda rows: rows.append(
                {
                    "Execution ID": "EXAMPLE",
                    "Test Case ID": case_id,
                    "Executor": "Agent",
                    "Execution Mode": "AGENT_GUIDED_INTERACTIVE",
                    "Execution Date": "2026-12-16",
                    "Build version": "example",
                    "Environment": "test",
                    "Browser": "Edge",
                    "Status": "PASS",
                    "Actual Result": "Observed",
                    "Evidence Reference": "journal.json",
                    "Defect Reference": "",
                }
            ),
        )
        with self.assertRaisesRegex(ValueError, "invalid mode/status"):
            builder.validate()


if __name__ == "__main__":
    unittest.main()
