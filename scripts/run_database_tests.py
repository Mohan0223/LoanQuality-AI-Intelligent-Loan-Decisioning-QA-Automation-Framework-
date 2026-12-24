"""Pass private local test configuration to independent QA without CLI secrets."""

import argparse
import getpass
import os
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values
from run_frontend_tests import junit_is_green

ROOT = Path(__file__).resolve().parents[1]


def main(report_label: str = "phase2-database") -> int:
    values = dotenv_values(ROOT / ".env")
    environment = os.environ.copy()
    for name in ("TEST_DATABASE_URL", "TEST_RUNTIME_DATABASE_URL"):
        value = environment.get(name) or values.get(name)
        if not value:
            raise ValueError(f"{name} is missing; run project setup before database verification.")
        environment[name] = value
    python = ROOT / "qa/.venv/Scripts/python.exe"
    process_user = os.getlogin() if os.name == "nt" else getpass.getuser()
    cache = ROOT / ".local/pytest-cache" / process_user / "qa"
    completed = subprocess.run(
        [
            str(python),
            "-m",
            "pytest",
            "tests/database",
            "-o",
            f"cache_dir={cache}",
            f"--html=reports/{report_label}.html",
            "--self-contained-html",
            f"--junitxml=reports/{report_label}.xml",
        ],
        cwd=ROOT / "qa",
        env=environment,
        check=False,
    )
    if completed.returncode:
        return completed.returncode
    return 0 if junit_is_green(ROOT / f"qa/reports/{report_label}.xml") else 2


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--report-label",
        choices=(
            "phase2-database",
            "phase3-database",
            "phase4-database",
            "phase5-database",
            "phase6-database",
            "phase7-database",
            "phase8-database",
            "phase11-database",
            "core-review-database",
            "core-evidence-database",
        ),
        default="phase2-database",
    )
    sys.exit(main(parser.parse_args().report_label))
