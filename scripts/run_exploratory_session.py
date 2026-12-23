"""Own test services for an agent-guided interactive session; never a manual-pass runner."""

import os
import secrets
import shutil
import subprocess
import sys
from contextlib import ExitStack
from uuid import uuid4

from dotenv import dotenv_values
from run_frontend_tests import ROOT, assert_port_available, stop_owned, wait_until_ready


def main() -> int:
    for port in (8001, 5173):
        assert_port_available(port)
    node = shutil.which("node")
    if node is None:
        raise ValueError("The locked local Node setup is required.")
    values = dotenv_values(ROOT / ".env")
    environment = os.environ.copy()
    for name in ("TEST_DATABASE_URL", "TEST_RUNTIME_DATABASE_URL"):
        value = environment.get(name) or values.get(name)
        if not value:
            raise ValueError("Run project setup before exploratory testing.")
        environment[name] = value
    environment.update(
        TEST_JWT_SECRET=secrets.token_urlsafe(64),
        QA_OWNS_TEST_AUTH_SCOPE="1",
        API_BASE_URL="http://127.0.0.1:8001",
        AUTH_API_BASE_URL="http://127.0.0.1:8001",
        VITE_API_BASE_URL="http://127.0.0.1:8001",
        PLAYWRIGHT_BASE_URL="http://127.0.0.1:5173",
        AUTH_MAILBOX_DIR=str(ROOT / ".local/mail/test"),
    )
    processes = []
    run_id = uuid4().hex
    with ExitStack() as stack:
        api_log = stack.enter_context((ROOT / f".local/phase9-api-{run_id}.log").open("wb"))
        ui_log = stack.enter_context((ROOT / f".local/phase9-ui-{run_id}.log").open("wb"))
        try:
            processes.append(
                subprocess.Popen(
                    [sys.executable, str(ROOT / "scripts/start-test-backend.py")],
                    cwd=ROOT,
                    env=environment,
                    stdout=api_log,
                    stderr=subprocess.STDOUT,
                )
            )
            processes.append(
                subprocess.Popen(
                    [
                        node,
                        str(ROOT / "frontend/node_modules/vite/bin/vite.js"),
                        "--host",
                        "127.0.0.1",
                        "--port",
                        "5173",
                        "--strictPort",
                    ],
                    cwd=ROOT / "frontend",
                    env=environment,
                    stdout=ui_log,
                    stderr=subprocess.STDOUT,
                )
            )
            wait_until_ready(processes)
            return subprocess.call(
                [
                    str(ROOT / "qa/.venv/Scripts/python.exe"),
                    "-u",
                    str(ROOT / "qa/exploration/interactive.py"),
                ],
                cwd=ROOT,
                env=environment,
            )
        finally:
            for process in reversed(processes):
                stop_owned(process)


if __name__ == "__main__":
    raise SystemExit(main())
