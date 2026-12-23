"""Provision private synthetic data in QA, run Newman over stdin, clean owned rows."""

import argparse
import json
import shutil
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "qa"))


def main(probe=False):
    from clients.api import complete_owned_draft, sign_in, verify, write
    from fixtures.accounts import PASSWORD
    from fixtures.database import guarded_connection
    from fixtures.http import isolated_http_target
    from fixtures.kyc import add_documents

    connection = guarded_connection("TEST_DATABASE_URL", "loanquality_test")
    try:
        with ExitStack() as stack:
            first = stack.enter_context(isolated_http_target(connection))
            second = stack.enter_context(isolated_http_target(connection))
            applicant = sign_in(first)
            other = sign_in(second)
            path, loan = complete_owned_draft(applicant)
            add_documents(applicant, loan["id"])
            assert verify(applicant, loan["id"]).status_code == 200
            current = applicant.get(path).json()["data"]
            assert write(applicant, "POST", "/api/v1/auth/logout", {}).status_code == 204
            assert write(other, "POST", "/api/v1/auth/logout", {}).status_code == 204
            values = {
                "base_url": "http://127.0.0.1:8001",
                "test_user_email": first[1],
                "second_user_email": second[1],
                "test_user_password": PASSWORD,
                "application_id": loan["id"],
                "application_revision": current["row_version"],
                "create_key": uuid4().hex,
                "assessment_key": uuid4().hex,
            }
            node_executable = shutil.which("node")
            if node_executable is None:
                raise RuntimeError("Node is required for Newman.")
            completed = subprocess.run(
                [node_executable, str(ROOT / "postman/run.cjs")],
                input=json.dumps({"values": values, "probe": probe}),
                text=True,
                capture_output=True,
                cwd=ROOT,
            )
            try:
                summary = json.loads(completed.stdout)
                assert set(summary) == {"requests", "assertions", "failures", "passed"}
                print(json.dumps(summary))
            except (ValueError, AssertionError):
                print("Newman did not emit a valid safe summary; private process output omitted.")
                return 2
            if completed.returncode == 0:
                rows = connection.execute(
                    "SELECT (SELECT count(*) FROM decision_executions WHERE application_id=%s), "
                    "(SELECT count(*) FROM loan_decisions WHERE application_id=%s)",
                    (loan["id"], loan["id"]),
                ).fetchone()
                assert rows == (1, 1)
                connection.rollback()
            return completed.returncode
    finally:
        connection.rollback()
        connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", action="store_true")
    raise SystemExit(main(parser.parse_args().probe))
