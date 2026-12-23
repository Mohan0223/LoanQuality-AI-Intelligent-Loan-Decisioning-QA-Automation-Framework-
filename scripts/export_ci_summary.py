"""Export report counts/hashes only; never export case names, bodies or failure text."""

import argparse
import hashlib
import json
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = {
    "backend": "backend/reports/core-backend.xml",
    "http": "qa/reports/phase11-auth-http.xml",
    "database": "qa/reports/phase11-database.xml",
    "newman": "qa/reports/phase11-newman.xml",
    "browser": "qa/reports/phase10-edge-browser.xml",
}


def summarize_report(path):
    try:
        body = path.read_bytes()
        document = ET.fromstring(body)
        suites = list(document.iter("testsuite"))
        cases = list(document.iter("testcase"))
        totals = {name: 0 for name in ("tests", "failures", "errors", "skipped")}
        if not suites:
            raise ValueError("Missing suite")
        for suite in suites:
            # Current reporters emit flat suites; reject ambiguity rather than double-counting.
            if suite.find("testsuite") is not None:
                raise ValueError("Nested suite")
            counts = {key: int(suite.attrib[key]) for key in totals}
            if any(value < 0 for value in counts.values()):
                raise ValueError("Negative count")
            children = suite.findall("testcase")
            if counts["tests"] != len(children):
                raise ValueError("Counter mismatch")
            for key, tag in (("failures", "failure"), ("errors", "error"), ("skipped", "skipped")):
                if counts[key] != sum(case.find(tag) is not None for case in children):
                    raise ValueError("Outcome mismatch")
            for key in totals:
                totals[key] += counts[key]
        if totals["tests"] != len(cases):
            raise ValueError("Unaccounted testcase outside a suite")
        passed = bool(cases) and all(totals[key] == 0 for key in ("failures", "errors", "skipped"))
        return {
            "valid": True,
            "passed": passed,
            "counts": totals,
            "sha256": hashlib.sha256(body).hexdigest(),
        }
    except (OSError, ET.ParseError, KeyError, ValueError):
        # Never serialize exception text: it may contain XML or local credentials.
        return {"valid": False, "passed": False, "counts": None, "sha256": None}


def summarize(root, job_status, commit=""):
    if job_status not in {"success", "failure", "cancelled", "local"}:
        raise ValueError("Unsupported job status")
    if commit and re.fullmatch(r"[0-9a-fA-F]{40}", commit) is None:
        raise ValueError("Invalid commit identifier")
    reports = {name: summarize_report(root / path) for name, path in REPORTS.items()}
    return {
        "scope": "Automated report metadata only; not human/core acceptance",
        "job_status": job_status,
        "commit": commit or None,
        "reports": reports,
        "passed": job_status in {"success", "local"} and all(r["passed"] for r in reports.values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--job-status", choices=("success", "failure", "cancelled", "local"), required=True
    )
    parser.add_argument("--output", type=Path, default=ROOT / "ci-results/summary.json")
    args = parser.parse_args()
    report = summarize(ROOT, args.job_status, os.environ.get("GITHUB_SHA", ""))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": report["passed"], "job_status": report["job_status"]}))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
