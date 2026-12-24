"""Own a test API process, run independent HTTP QA, and stop the owned process."""

import argparse
import getpass
import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import httpx
from dotenv import dotenv_values
from run_frontend_tests import junit_is_green

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "http://127.0.0.1:8001"


def main(report_label: str = "phase3-auth-http", newman: bool = False, probe: bool = False) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as port_probe:
        if port_probe.connect_ex(("127.0.0.1", 8001)) == 0:
            raise ValueError("Port 8001 is occupied; the QA runner will only use its own API.")
    values = dotenv_values(ROOT / ".env")
    environment = os.environ.copy()
    # A QA server has its own credential/rate scope. Repeating regression runs must
    # not exhaust another run's IP buckets or rotate the persisted development/test keys.
    environment["TEST_JWT_SECRET"] = secrets.token_urlsafe(64)
    environment["QA_OWNS_TEST_AUTH_SCOPE"] = "1"
    for name in ("TEST_DATABASE_URL", "TEST_RUNTIME_DATABASE_URL"):
        value = environment.get(name) or values.get(name)
        if not value:
            raise ValueError(f"{name} is missing; run project setup.")
        environment[name] = value
    environment["AUTH_API_BASE_URL"] = BASE_URL
    environment["API_BASE_URL"] = BASE_URL
    environment["API_EXPECTED_ENV"] = "test"
    environment["AUTH_MAILBOX_DIR"] = str(ROOT / ".local/mail/test")
    process_user = os.getlogin() if os.name == "nt" else getpass.getuser()
    cache = ROOT / ".local/pytest-cache" / process_user / "qa"
    temporary = ROOT / ".local/test-temp" / process_user / uuid4().hex
    temporary.parent.mkdir(parents=True, exist_ok=True)
    log_path = ROOT / ".local" / f"test-api-{uuid4().hex}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8") as log:
        server = subprocess.Popen(
            [sys.executable, str(ROOT / "scripts/start-test-backend.py")],
            cwd=ROOT,
            env=environment,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 30
            with httpx.Client(base_url=BASE_URL, timeout=1.0) as client:
                while True:
                    if server.poll() is not None:
                        raise RuntimeError("The owned test API exited; inspect its private log.")
                    try:
                        response = client.get("/api/v1/system/version")
                        if response.status_code == 200:
                            if response.json()["data"]["environment"] != "test":
                                raise RuntimeError(
                                    "The QA API did not identify the test environment."
                                )
                            ready = client.get("/health/ready")
                            if ready.status_code == 200:
                                break
                    except httpx.TransportError:
                        pass
                    if time.monotonic() >= deadline:
                        raise RuntimeError(
                            "The owned test API did not become ready within 30 seconds."
                        )
                    time.sleep(0.1)
            arguments = [
                str(ROOT / "qa/.venv/Scripts/python.exe"),
                "-m",
                "pytest",
                "-c",
                str(ROOT / "qa/pytest.ini"),
                "tests/auth",
                "tests/smoke/test_foundation.py",
                "-o",
                f"cache_dir={cache}",
                f"--basetemp={temporary}",
                f"--html=reports/{report_label}.html",
                "--self-contained-html",
                f"--junitxml=reports/{report_label}.xml",
                "--tb=short",
            ]
            if newman:
                arguments = [
                    str(ROOT / "qa/.venv/Scripts/python.exe"),
                    str(ROOT / "qa/newman/run.py"),
                ]
                if probe:
                    arguments.append("--probe")
            completed = subprocess.run(
                arguments,
                cwd=ROOT / "qa",
                env=environment,
                check=False,
            )
            if completed.returncode:
                return completed.returncode
            label = "phase11-newman" if newman else report_label
            return 0 if junit_is_green(ROOT / f"qa/reports/{label}.xml") else 2
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report-label",
        choices=(
            "phase3-auth-http",
            "phase4-auth-http",
            "phase5-auth-http",
            "phase6-auth-http",
            "phase7-auth-http",
            "phase8-auth-http",
            "phase11-auth-http",
            "core-review-http",
            "core-evidence-http",
        ),
        default="phase3-auth-http",
    )
    parser.add_argument("--newman", action="store_true")
    parser.add_argument("--probe", action="store_true")
    arguments = parser.parse_args()
    if arguments.probe and not arguments.newman:
        parser.error("--probe requires --newman")
    sys.exit(main(arguments.report_label, arguments.newman, arguments.probe))
