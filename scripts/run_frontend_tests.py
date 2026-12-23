"""Own isolated API/Vite processes, execute browser QA, and stop only owned processes."""

import argparse
import getpass
import hashlib
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4

import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
API_URL = "http://127.0.0.1:8001"
FRONTEND_URL = "http://127.0.0.1:5173"


def assert_port_available(port: int) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            raise ValueError(f"Port {port} is occupied; browser QA requires its own process.")


def wait_until_ready(processes: list[subprocess.Popen[bytes]]) -> None:
    deadline = time.monotonic() + 40
    with httpx.Client(timeout=1.0) as client:
        while True:
            if any(process.poll() is not None for process in processes):
                raise RuntimeError("An owned browser-QA server exited; inspect its private log.")
            try:
                version = client.get(f"{API_URL}/api/v1/system/version")
                ready = client.get(f"{API_URL}/health/ready")
                frontend = client.get(FRONTEND_URL)
                if version.status_code == 200:
                    if version.json()["data"]["environment"] != "test":
                        raise RuntimeError(
                            "Browser QA refuses an API outside the test environment."
                        )
                    if (
                        ready.status_code == 200
                        and ready.json()["data"].get("database") == "connected"
                        and frontend.status_code == 200
                    ):
                        return
            except httpx.TransportError:
                pass
            if time.monotonic() >= deadline:
                raise RuntimeError(
                    "The owned browser-QA servers did not become ready in 40 seconds."
                )
            time.sleep(0.1)


def stop_owned(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def junit_is_green(path: Path) -> bool:
    """A required browser gate rejects empty, skipped, inconsistent or malformed reports."""
    try:
        root = ET.parse(path).getroot()
        suites = list(root.iter("testsuite"))
        cases = list(root.iter("testcase"))
        if not suites or not cases:
            return False
        for suite in suites:
            values = {
                key: int(suite.attrib[key]) for key in ("tests", "failures", "errors", "skipped")
            }
            if values["tests"] != len(list(suite.iter("testcase"))):
                return False
            if any(values[key] != 0 for key in ("failures", "errors", "skipped")):
                return False
        return not any(
            case.find(tag) is not None for case in cases for tag in ("failure", "error", "skipped")
        )
    except (OSError, ET.ParseError, KeyError, ValueError):
        return False


def main(
    match: str | None = None,
    phase: str = "phase4",
    engine: str = "edge",
    headed: bool = False,
    mark: str | None = None,
    node: str | None = None,
    probe: bool = False,
    last_failed: bool = False,
) -> int:
    prefix = f"{phase}-{engine}" if phase == "phase10" else phase
    report_label = prefix + ("-failure-probe" if probe else "-browser")
    if not probe and any((match, mark, node, last_failed)):
        report_label += "-targeted"
    if node:
        module = node.split("::", 1)[0]
        if ".." in Path(module).parts or not (
            module.startswith("tests/frontend/") or module == "tests/smoke/test_frontend.py"
        ):
            raise ValueError("Browser node must identify an owned frontend/smoke module.")
    for port in (8001, 5173):
        assert_port_available(port)
    node_executable = shutil.which("node")
    vite = ROOT / "frontend/node_modules/vite/bin/vite.js"
    if not node_executable or not vite.is_file():
        raise ValueError("Node and the locked frontend dependencies are required for browser QA.")
    values = dotenv_values(ROOT / ".env")
    environment = os.environ.copy()
    environment["TEST_JWT_SECRET"] = secrets.token_urlsafe(64)
    digest = hashlib.sha256()
    for directory in ("frontend/src", "backend/app", "qa", "scripts"):
        for source in sorted((ROOT / directory).rglob("*")):
            if any(part in {".venv", "__pycache__", "reports"} for part in source.parts):
                continue
            if source.is_file() and source.suffix in {".py", ".ts", ".tsx", ".css", ".ini", ".ps1"}:
                digest.update(source.relative_to(ROOT).as_posix().encode())
                digest.update(source.read_bytes())
    for name in ("TEST_DATABASE_URL", "TEST_RUNTIME_DATABASE_URL"):
        value = environment.get(name) or values.get(name)
        if not value:
            raise ValueError(f"{name} is missing; run setup before browser QA.")
        environment[name] = value
    environment.update(
        {
            "API_BASE_URL": API_URL,
            "AUTH_API_BASE_URL": API_URL,
            "API_EXPECTED_ENV": "test",
            "PLAYWRIGHT_BASE_URL": FRONTEND_URL,
            "AUTH_MAILBOX_DIR": str(ROOT / ".local/mail/test"),
            "VITE_API_BASE_URL": API_URL,
            "QA_REPORT_PHASE": phase,
            "QA_OWNS_TEST_AUTH_SCOPE": "1",
            "QA_BROWSER": engine,
            "QA_RUN_ID": uuid4().hex,
            "QA_BUILD_SHA256": digest.hexdigest(),
            "PLAYWRIGHT_BROWSERS_PATH": str(ROOT / ".local/playwright-browsers"),
        }
    )
    process_user = os.getlogin() if os.name == "nt" else getpass.getuser()
    temporary = ROOT / ".local/test-temp" / process_user / uuid4().hex
    temporary.parent.mkdir(parents=True, exist_ok=True)
    cache = ROOT / ".local/pytest-cache" / process_user / f"qa-{engine}"
    local = ROOT / ".local"
    local.mkdir(exist_ok=True)
    run_id = uuid4().hex
    processes: list[subprocess.Popen[bytes]] = []
    with ExitStack() as stack:
        api_log = stack.enter_context((local / f"{phase}-api-{run_id}.log").open("wb"))
        ui_log = stack.enter_context((local / f"{phase}-ui-{run_id}.log").open("wb"))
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
            # Launch Node directly: terminating this process also terminates Vite,
            # rather than leaving a grandchild created by an npm command shim.
            processes.append(
                subprocess.Popen(
                    [
                        node_executable,
                        str(vite),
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
            arguments = [
                str(ROOT / "qa/.venv/Scripts/python.exe"),
                "-m",
                "pytest",
                "-p",
                "fixtures.browser",
                "-c",
                str(ROOT / "qa/pytest.ini"),
                *(
                    ["diagnostics/failure_probe.py"]
                    if probe
                    else [node]
                    if node
                    else ["tests/frontend", "tests/smoke/test_frontend.py"]
                ),
                "--qa-browser",
                engine,
                "-o",
                f"cache_dir={cache}",
                f"--basetemp={temporary}",
                f"--html=reports/{report_label}.html",
                "--self-contained-html",
                f"--junitxml=reports/{report_label}.xml",
                "--tb=short",
            ]
            if match:
                arguments.extend(["-k", match])
            if mark:
                arguments.extend(["-m", mark])
            if headed:
                arguments.append("--qa-headed")
            if last_failed:
                arguments.extend(["--lf", "--lfnf=none"])
            completed = subprocess.run(
                arguments,
                cwd=ROOT / "qa",
                env=environment,
                check=False,
            )
            if completed.returncode:
                for suffix in ("html", "xml"):
                    report = ROOT / f"qa/reports/{report_label}.{suffix}"
                    if report.is_file():
                        shutil.copyfile(
                            report, report.with_name(f"{report_label}-failed-{run_id}.{suffix}")
                        )
            if completed.returncode:
                return completed.returncode
            # A required skipped/empty suite cannot masquerade as a green gate.
            return 0 if junit_is_green(ROOT / f"qa/reports/{report_label}.xml") else 2
        finally:
            for process in reversed(processes):
                stop_owned(process)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--match", help="Run only collected browser cases matching this pytest expression."
    )
    parser.add_argument(
        "--phase",
        choices=("phase4", "phase5", "phase6", "phase7", "phase8", "phase9", "phase10"),
        default="phase4",
    )
    parser.add_argument(
        "--browser", choices=("edge", "chromium", "firefox", "webkit"), default="edge"
    )
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--mark", help="Pytest marker expression")
    parser.add_argument("--node", help="One owned frontend module or module::test node")
    parser.add_argument(
        "--last-failed", action="store_true", help="Rerun cached failures; empty is not success"
    )
    parser.add_argument(
        "--probe", action="store_true", help="Opt-in diagnostic test; intentionally exits nonzero"
    )
    arguments = parser.parse_args()
    raise SystemExit(
        main(
            arguments.match,
            arguments.phase,
            arguments.browser,
            arguments.headed,
            arguments.mark,
            arguments.node,
            arguments.probe,
            arguments.last_failed,
        )
    )
