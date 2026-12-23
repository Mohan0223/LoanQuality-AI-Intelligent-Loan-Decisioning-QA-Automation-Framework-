# Phase 10 independent Playwright framework

The independent Python QA environment now has reusable account, loan, KYC, calculator, history and detail page objects; shared synthetic journey factories; configured browser/context fixtures; named smoke/regression/E2E selections; and actual failure artifacts. No QA module imports the backend application. Application business rules and expected numerical outcomes remain in tests or independent oracles, rather than page objects.

## Architecture and file responsibilities

```mermaid
flowchart LR
    Runner[Owned service runner] --> Tests[Pytest tests and independent assertions]
    Tests --> Flows[Synthetic journey factories]
    Flows --> Pages[Semantic page objects]
    Pages --> UI[Local React portal]
    UI --> API[Isolated test API]
    Tests --> DB[Guarded PostgreSQL reads and owned cleanup]
    Tests --> Reports[JUnit / HTML / structured results]
    Pages --> Diagnostics[Restricted failure screenshots / public traces and video]
```

- `qa/pages/base.py`: configured-origin navigation and exact heading locators.
- `qa/pages/portal.py`: registration, verification, sign-in/out and private field handling; no exported private-fill call log on failure.
- `qa/pages/loans.py`: draft wizard, requirements, submission, owned history and outcome locators.
- `qa/pages/kyc.py`: generated template download/upload and mock verification controls.
- `qa/pages/calculator.py`: scenario and saved calculation actions; independent amortization expectations stay in `qa/fixtures/finance_oracle.py`.
- `qa/flows/applicant.py`: reusable verified-account/draft/evidence/assessment setup. Test modules no longer import one another.
- `qa/fixtures/accounts.py`: fresh private random passwords per QA process; no permanent seeded credentials or copied authenticated storage state.
- `qa/fixtures/browser.py`: session settings/browser, fresh function contexts, page-error detection, report hooks and restricted diagnostic retention.
- `qa/tests/frontend/conftest.py`: real URL/mail/test-database guards, unique generated accounts, exact ownership cleanup and owned ephemeral rate-bucket isolation.
- `scripts/run_frontend_tests.py`: own API/Vite processes, fresh ephemeral signing/rate scope, source fingerprint, selected QA subprocess and strict JUnit gate; cleanup in `finally`.
- `scripts/tests/test_browser_gate.py`: negative checks for empty/missing/malformed/skipped/inconsistent/hidden-failure reports.
- `qa/diagnostics/failure_probe.py`: explicitly selected intentional public failure; excluded from normal testpaths and browser suite collection.

Existing HTTPX client and guarded Psycopg fixtures remain the independent API/database layers. HTML/JUnit plus structured execution/context JSON are the current reporting layer. Full API/Postman expansion is Phase 11. Allure, CI, advanced parallel workloads and broad accessibility/visual coverage are later work; no unsupported command is presented as completed capability.

## Install and run

The locked QA requirements pin Playwright separately from the backend. Browser binaries are version-specific; use the QA interpreter, as described by the [Playwright browser installation documentation](https://playwright.dev/python/docs/browsers). No Python dependency was added or upgraded in this phase.

```powershell
# Project root; locked dependencies must already be installed through setup.
& './scripts/install-qa-browsers.ps1'
& './scripts/setup-local.ps1' -PythonExe 'D:/Anaconda/python.exe'
& './scripts/verify-phase10.ps1'
# Optional complete configured-engine matrix; report scope depends on actual execution.
& './scripts/verify-phase10.ps1' -AllBrowsers
```

The installer stores the pinned Chromium/Firefox/WebKit and associated runtime binaries under ignored `.local/playwright-browsers`; it does not replace system Edge. The runner keeps ports8001/5173 and test DB55432 explicit. Keep API/Vite ports free. It refuses an occupied port, and terminates only child processes it created. Setup preserves database keys/reference data. Run serially against this owned target; starting competing runners on the same ports is refused.

```powershell
# Complete implemented browser regression, default headless.
& 'backend/.venv/Scripts/python.exe' scripts/run_frontend_tests.py --phase phase10 --browser edge
# Selected configured browser; does not silently fall back to Edge.
& 'backend/.venv/Scripts/python.exe' scripts/run_frontend_tests.py --phase phase10 --browser chromium --mark smoke
& 'backend/.venv/Scripts/python.exe' scripts/run_frontend_tests.py --phase phase10 --browser firefox --mark smoke
& 'backend/.venv/Scripts/python.exe' scripts/run_frontend_tests.py --phase phase10 --browser webkit --mark smoke
# Keyword, marker, module, or exact test selection.
& 'backend/.venv/Scripts/python.exe' scripts/run_frontend_tests.py --phase phase10 --match kyc
& 'backend/.venv/Scripts/python.exe' scripts/run_frontend_tests.py --phase phase10 --mark 'regression and security'
& 'backend/.venv/Scripts/python.exe' scripts/run_frontend_tests.py --phase phase10 --mark e2e
& 'backend/.venv/Scripts/python.exe' scripts/run_frontend_tests.py --phase phase10 --node tests/frontend/test_journey_integrity.py
& 'backend/.venv/Scripts/python.exe' scripts/run_frontend_tests.py --phase phase10 --node 'tests/frontend/test_journey_integrity.py::test_fresh_browser_context_has_no_previous_applicants_session'
# Explicit interactive debugging; capability provided, headed results are not assumed.
& 'backend/.venv/Scripts/python.exe' scripts/run_frontend_tests.py --phase phase10 --headed --match kyc
# Same-engine failure cache; no cached failures produces nonzero empty selection.
& 'backend/.venv/Scripts/python.exe' scripts/run_frontend_tests.py --phase phase10 --last-failed
```

`qa/pytest.ini` declares strict markers, including smoke, sanity, regression, ui, api, unit, integration, database, e2e, security, critical and later graph/performance/ml/contract/accessibility/visual/slow categories. Declaring a marker does not implement its suite. Only select categories with actual collected cases; zero selected cases fail. No automatic retry conceals a failing case. Targeted reruns have separate report names; failed reports retain unique suffixes.

Direct independent execution is also supported against already running services. Run from `qa`, configure `PLAYWRIGHT_BASE_URL`, `API_BASE_URL`, `AUTH_MAILBOX_DIR` and private test DB URLs in the process environment without printing them. Business cleanup requires exactly the owned test service/database identities; selecting development/production is deliberately unsupported. Public readiness uses loopback URLs without privileged database fixtures. Browser settings use `QA_BROWSER` or `--qa-browser`, and `--qa-headed`. When using custom options directly, load the fixture plugin explicitly:

```powershell
# From qa; collection has no service side effects.
& './.venv/Scripts/python.exe' -m pytest -p fixtures.browser -c pytest.ini tests/frontend tests/smoke/test_frontend.py --collect-only -q
# With independently running/configured test services:
& './.venv/Scripts/python.exe' -m pytest -p fixtures.browser -c pytest.ini tests/smoke/test_frontend.py --qa-browser firefox --html=reports/direct-smoke.html --self-contained-html --junitxml=reports/direct-smoke.xml
```

The owned runner is the recommended path because it sets the private ephemeral rate/signing scope, target identity, source fingerprint and artifact run ID. Manual DB cleanup or broad table resets are unnecessary.

## Locator, isolation and evidence contracts

Prefer role/name and associated-label locators. Exact names distinguish repeated submit/download actions. Use text for visible status, heading and reason assertions; CSS is limited to document structure (`#main-content`) and explicit privacy masking. Placeholder/test-ID locators can supplement ambiguous controls when needed. No XPath or positional selector is required. Playwright assertions wait for page state; no blanket test retry or fixed sleep was added.

The session browser is reused, while each `page` fixture creates a fresh context and closes it. Separate tabs deliberately share cookies only in tests of same-session races. A new explicit context is checked to begin without the preceding applicant's cookies/session. Accounts use unique example.test identifiers; fixtures remove only that run's accounts and dependent loans/KYC/decisions. Real government identifiers, arbitrary documents, persistent storage-state files and default admin passwords are not used.

Normal business tests retain a **masked failure screenshot only**, excluding credential/token forms, plus safe context/execution JSON. They do not record raw auth traffic, passwords, tokens or document downloads in traces/videos. The hook redacts generated fixture passwords from failure text. Context JSON identifies browser version, source hash, artifact policy and page-error flag; final `execution.json` and JUnit reports are authoritative for all setup/call/teardown outcomes, including later cleanup failures.

Only the two reviewed public readiness tests and the intentional public diagnostic probe carry `safe_artifacts`. Their fresh unauthenticated contexts prohibit mutation and auth operations beyond the initial unauthenticated session read. They retain screenshot, trace and video **only on failure**, and delete passing trace/video output. This marker is a reviewed scope contract, not a guarantee for arbitrary new test code: do not add login/token/private-document operations to it. Browser traces can contain network and DOM information; see [Trace Viewer](https://playwright.dev/python/docs/trace-viewer). Videos are finalized after context close, following [Playwright's video lifecycle](https://playwright.dev/python/docs/videos).

Artifacts live in ignored `qa/reports/phase10-artifacts/<run>/<engine>/<test-hash>/`. HTML/XML and named screenshots have phase/engine prefixes so the Phase 8/9 evidence is preserved. Do not upload raw local mail/auth captures. Before sharing a retained artifact, review its scope and run the bounded secret checks described in the verification record.

```powershell
# Deliberate harness validation: exits 1 after confirming live readiness.
& 'backend/.venv/Scripts/python.exe' scripts/run_frontend_tests.py --phase phase10 --probe
# Inspect its reviewed public trace locally using the emitted artifact directory.
& 'qa/.venv/Scripts/python.exe' -m playwright show-trace '<artifact-directory>/trace.zip'
```

The verifier treats only the exact named probe assertion as expected and keeps it separate from application pass counts. An unrelated setup/error, missing case, skip or malformed report cannot satisfy the negative check. The report gate rejects inconsistent counters or failure elements even if an outer counter claims zero failures.

## Coverage and remaining dependencies

The implemented suite covers public status/recovery, auth lifecycle and role/session revocation, responsive navigation, draft persistence/rebase, financial oracles, generated KYC/upload/private download/provider recovery, synthetic decision outcomes, exact-owner visibility, independent contexts and persisted replay uniqueness. Added manual-review routing stops at MANUAL_REVIEW; staff resolution/override still depends on Phase 14. Provider-failure UI is tested without fabricating a business rejection; assigned decision recovery remains API-level evidence until its staff UI exists.

The six mandatory journey families remain separately tracked. Approval/rejection, technical failure, duplicate submission and unauthorized-resource access have browser evidence; manual-review routing is not manual resolution. No new human manual case is marked PASS, no code coverage percentage is inferred, and no test count is treated as full lending-platform acceptance.

`pytest-xdist` and Allure are not installed in this locked environment. Parallel business workers require separate owned services/rate scopes and proven fixture isolation before adoption; `pytest -n` is not a supported command here. Three-engine launch/smoke support is distinct from a full three-browser regression claim. The actual engine/test scope, failure history, binary versions, diagnostics checks and final cleanup are recorded in [Phase 10 verification](phase-10-verification.md).
