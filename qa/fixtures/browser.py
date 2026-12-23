"""Configured isolated contexts and bounded, explicitly public failure diagnostics."""

import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
UI_ORIGIN = "http://127.0.0.1:5173"


@dataclass(frozen=True)
class BrowserSettings:
    engine: str
    headed: bool
    ui_url: str
    api_url: str
    output: Path


def pytest_addoption(parser):
    group = parser.getgroup("loanquality-browser")
    group.addoption("--qa-browser", choices=("edge", "chromium", "firefox", "webkit"))
    group.addoption("--qa-headed", action="store_true", default=False)


def pytest_configure(config):
    config._qa_reports = []


@pytest.fixture(scope="session")
def browser_settings(pytestconfig):
    engine = pytestconfig.getoption("--qa-browser") or os.environ.get(
        "QA_BROWSER", "edge" if sys.platform == "win32" else "chromium"
    )
    if engine not in {"edge", "chromium", "firefox", "webkit"}:
        pytest.fail("Unsupported QA_BROWSER.", pytrace=False)
    ui = os.environ.get("PLAYWRIGHT_BASE_URL", UI_ORIGIN).rstrip("/")
    api = os.environ.get("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    for address in (ui, api):
        parts = urlsplit(address)
        if (
            parts.scheme != "http"
            or parts.hostname != "127.0.0.1"
            or any((parts.username, parts.password, parts.query, parts.fragment, parts.path))
        ):
            pytest.fail(
                "Browser QA requires a credential-free local loopback origin.", pytrace=False
            )
    run_id = os.environ.get("QA_RUN_ID", uuid4().hex)
    if re.fullmatch(r"[a-z0-9-]{1,64}", run_id) is None:
        pytest.fail("Invalid QA run identifier.", pytrace=False)
    output = ROOT / "qa/reports/phase10-artifacts" / run_id / engine
    output.mkdir(parents=True, exist_ok=True)
    settings = BrowserSettings(engine, pytestconfig.getoption("--qa-headed"), ui, api, output)
    pytestconfig._qa_browser_output = output
    return settings


@pytest.fixture(scope="session")
def browser(browser_settings):
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / ".local/playwright-browsers"))
    with sync_playwright() as playwright:
        engine = browser_settings.engine
        browser_type = getattr(playwright, "chromium" if engine == "edge" else engine)
        options = {"headless": not browser_settings.headed}
        if engine == "edge":
            options["channel"] = os.environ.get("BROWSER_CHANNEL", "msedge")
        launched = browser_type.launch(**options)
        yield launched
        launched.close()


def _public_only(route):
    """Diagnostic smoke contexts cannot make authenticated/mutating API calls."""
    request = route.request
    path = urlsplit(request.url).path
    if (
        "/api/v1/auth/" in path
        and path != "/api/v1/auth/me"
        or request.method not in {"GET", "HEAD", "OPTIONS"}
    ):
        route.abort()
    else:
        route.continue_()


@pytest.fixture
def page(browser, browser_settings, request):
    identifier = hashlib.sha256(request.node.nodeid.encode()).hexdigest()[:20]
    output = browser_settings.output / identifier
    output.mkdir(exist_ok=True)
    public = request.node.get_closest_marker("safe_artifacts") is not None
    options = {"viewport": {"width": 1280, "height": 900}}
    if public:
        options["record_video_dir"] = str(output)
    context = browser.new_context(**options)
    if public:
        context.route("**/*", _public_only)
        context.tracing.start(screenshots=True, snapshots=True, sources=False)
    current = context.new_page()
    current.set_default_timeout(8000)
    errors = []
    current.on("pageerror", lambda _: errors.append(True))
    request.node._qa_artifacts = output
    yield current
    failed = bool(errors) or any(
        getattr(request.node, "rep_" + phase, None) and getattr(request.node, "rep_" + phase).failed
        for phase in ("setup", "call")
    )
    screenshot = False
    if failed and not current.is_closed():
        path = urlsplit(current.url).path
        credentials = current.locator('input[type="password"]').count() or path in {
            "/verify-email",
            "/reset-password",
        }
        if not credentials:
            current.screenshot(
                path=str(output / "failure.png"),
                full_page=True,
                mask=[current.locator("input, textarea, [data-sensitive]")],
            )
            screenshot = True
    if public:
        context.tracing.stop(path=str(output / "trace.zip") if failed else None)
    video = current.video
    context.close()
    if video:
        if failed:
            video.save_as(str(output / "failure.webm"))
        video.delete()
    metadata = {
        "test_id": request.node.nodeid,
        "at_utc": datetime.now(UTC).isoformat(),
        "engine": browser_settings.engine,
        "browser_version": browser.version,
        "result_at_context_close": "FAILED" if failed else "PASSED",
        "artifact_policy": "PUBLIC_TRACE_VIDEO" if public else "MASKED_SCREENSHOT_ONLY",
        "screenshot_retained": screenshot,
        "trace_retained": public and failed,
        "video_retained": public and failed,
        "unhandled_page_error": bool(errors),
        "human_manual_execution": False,
        "build_source_sha256": os.environ.get("QA_BUILD_SHA256", "not supplied"),
    }
    (output / "context.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    assert not errors, "The browser raised an unhandled application error."


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    setattr(item, "rep_" + report.when, report)
    if report.failed and report.longrepr:
        from fixtures.accounts import NEW_PASSWORD, PASSWORD

        safe = str(report.longrepr)
        for value in (NEW_PASSWORD, PASSWORD):
            safe = safe.replace(value, "[REDACTED]")
        report.longrepr = safe
    item.config._qa_reports.append(
        {
            "test_id": item.nodeid,
            "phase": report.when,
            "outcome": report.outcome,
            "failure_kind": type(call.excinfo.value).__name__ if call.excinfo else None,
        }
    )


def pytest_sessionfinish(session, exitstatus):
    output = getattr(session.config, "_qa_browser_output", None)
    if output:
        (output / "execution.json").write_text(
            json.dumps(
                {
                    "exit_status": int(exitstatus),
                    "reports": session.config._qa_reports,
                    "human_manual_execution": False,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
