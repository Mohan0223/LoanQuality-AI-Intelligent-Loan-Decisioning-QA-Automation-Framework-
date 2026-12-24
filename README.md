# Automated Loan Decisioning QA Framework

**LoanQuality AI** is an independent educational fintech application and QA framework for a B.Tech major project. It has no affiliation with Provenir. Synthetic data only.

**Application baseline:** Phase 8 adds deterministic synthetic risk/fraud assessment, typed configurable policies, explicit priority/reasons, immutable versions, simulation and historical replay. New portal submissions run a bounded synchronous mock assessment and display its outcome/assessed values; technical failures retain recoverable checkpoints. The full gate passed **599 distinct cases**. At that Phase 8 baseline, both databases were at **0006_policy_publication_keys** with 28 application tables. Earlier record-only submission/replay contracts remain preserved. At that Phase8 baseline, manual resolution and real lending were outside scope. The intended GitHub destination is confirmed; source publication and necessary CI repairs were explicitly approved; the hosted core workflow now passes.

**Current progress:** [Hosted core CI passes](https://github.com/Mohan0223/LoanQuality-AI-Intelligent-Loan-Decisioning-QA-Automation-Framework-/actions/runs/51285631480): **491 backend,59 HTTP,30 SQL,27 Newman requests and37 Edge cases**, plus reporter/framework and negative gates. [Verification](documentation/testing/core-ci-verification.md) records the fresh-install bootstrap fix, tested commit, uploaded metadata and remaining tooling/acceptance limits. The [Phase12 graph design](documentation/graph/phase-12-design.md) and26 planned graph cases are ready; Neo4j implementation remains pending the remaining core gates. All130 human cases remain NOT_RUN.

**Prior administrative verification:** reviewer/applicant screens and administrator assignment/grant controls passed636 backend,61 HTTP,31 SQL and44 Edge cases, plus25 framework checks/build. [Historical evidence](documentation/testing/core-review-administration-verification.md) records role separation and stale/uncertain request behavior at schema0008/59 operations.

**Request-delivery baseline:** explicit evidence-request publishing/cancellation, applicant-owned reads and encrypted local delivery are implemented. [Verification](documentation/testing/core-evidence-delivery-verification.md) passed772 backend,63 HTTP,32 SQL and25 framework cases, plus static and drift checks. Both databases are at0009 with33 tables; inventory is63 operations. Private notes and original assessment/KYC evidence are preserved. Controlled upload/fresh-verification acceptance, request UI and new hosted/human acceptance remain pending. No new browser run is claimed.

**Supplemental fulfillment update:** [upload/acceptance preflight](documentation/testing/core-fulfillment-domain-verification.md) now has183 new passing cases; the scoped run passed327 including existing request/resolution guards, plus backend static checks. [ADR0007](documentation/architecture/adr-0007-supplemental-review-evidence.md) defines separate immutable submissions and fresh exact-content verification. This is a domain step; runtime uploads/provider operations/acceptance/UI remain pending, with original KYC approval checks unchanged. The preceding full integration counts above remain historical.

Migration `0010_review_fulfillment` now adds separate submission, verification and acceptance tables in both local databases. Migration/setup safety passed six cases and strict MyPy passed. Runtime upload/provider/acceptance adapters remain the next step; no new API operation or UI is enabled.

The first runtime fulfillment routes are wired: supplemental `submission` and `verification` endpoints. Upload authenticates before reading the body, validates the exact synthetic template and stores encrypted content. Verification rechecks the stored hash and records a bounded local exact-template result. Staff acceptance remains separate.

## Start locally on Windows

The baseline uses 64-bit Python 3.13, Node 24 and PostgreSQL 18. Read [the full setup guide](documentation/environment/phase-1-setup.md) for installation links, exact versions, file explanations and troubleshooting.

From **PowerShell** in the project root, install locked dependencies and initialize/reuse the private local database:

    Set-Location -LiteralPath 'D:/Automated Loan Decisioning QA Framework'
    & './scripts/setup-local.ps1' -PythonExe 'D:/Anaconda/python.exe' -InstallDependencies
    & './scripts/migrate-database.ps1' -Environment development
    & './scripts/migrate-database.ps1' -Environment test
    & './scripts/seed-data.ps1' -Environment development
    & './scripts/seed-data.ps1' -Environment test

For subsequent starts, omit -InstallDependencies. Adjust executable paths only to verified compatible tools. Setup preserves credentials/data and generates separate private development/test authentication and document keys. Schema changes require the explicit migration commands above. Seeds create reference data without user accounts or default passwords.

In **two separate PowerShell terminals**, both at the project root:

    & './scripts/start-backend.ps1'

    & './scripts/start-frontend.ps1'

Open [the portal](http://127.0.0.1:5173) and [API documentation](http://127.0.0.1:8000/api/v1/docs) while those servers run. Register with synthetic details, verify using the private local email capture, and sign in. The [risk/decision guide](documentation/decisions/phase-8-risk-and-decisions.md) explains policy, assessed inputs, recovery and simulation. The [synthetic KYC guide](documentation/kyc/phase-7-synthetic-kyc.md) explains generated templates, private uploads, mock verification and retry/retention commands. The [financial calculation guide](documentation/finance/phase-6-financial-calculations.md) explains the calculator, saved estimates, rounding and fee conventions. The [loan management guide](documentation/loans/phase-5-loan-management.md) explains the five steps, persistence and retries. The [frontend guide](documentation/frontend/phase-4-design-system.md) describes account components; the [authentication guide](documentation/authentication/phase-3-authentication.md) covers local email and optional interactive administrator creation. No default account or password is supplied.

## Verify

With PostgreSQL running, verify the current phase:

    & './scripts/verify-phase8.ps1'

For the original API/browser foundation checks, keep backend/frontend running and use scripts/verify-phase1.ps1.

Phase 11 API/SQL/Newman verification: after local setup and locked `npm ci --ignore-scripts` in `postman`, run `scripts/verify-phase11.ps1`. See the Phase 11 guide for the private fixture flow, safe reports, audit threshold and unresolved tooling findings.

Phase 10 browser verification: run `scripts/install-qa-browsers.ps1` once, then `scripts/verify-phase10.ps1` with the isolated database running. See the Phase 10 guide for selected-engine/marker/node commands and evidence handling.

The Phase 8 verifier builds the frontend, checks backend types/lint/tests and database drift, runs independent SQL/HTTP regression, then runs Edge decision, KYC, calculator, loan and account journeys. It owns the test API on port 8001 and frontend on 5173 and stops them afterward; keep both ports free. [Phase 8 results](documentation/testing/phase-8-verification.md) record actual totals, artifacts, earlier failures and limits. [Phase 7 results](documentation/testing/phase-7-verification.md) retain synthetic document/KYC evidence. [Phase 6 results](documentation/testing/phase-6-verification.md) retain the financial baseline. [Phase 5 results](documentation/testing/phase-5-verification.md), [Phase 4 results](documentation/testing/phase-4-verification.md), [Phase 3 results](documentation/testing/phase-3-verification.md), [Phase 2 results](documentation/testing/phase-2-verification.md) and [Phase 1 results](documentation/testing/phase-1-verification.md) retain prior evidence. Lending outcomes, coverage percentages and load remain unmeasured.

Generated HTML/JUnit reports are in backend/reports/ and qa/reports/, ignored by Git. PostgreSQL uses loopback port 55432 and separate development/test databases and credentials. Generated .env and .local/ contain private state and stay outside Git. Stop foreground app processes with Ctrl+C; scripts/stop-local-database.ps1 stops only this project's database and preserves its data.

## Repository and roadmap

| Path | Purpose |
| --- | --- |
| backend/ | FastAPI account/loan/financial/KYC/decision APIs, Decimal/policy engines, mock providers, 28 tables, migrations and tests. |
| frontend/ | React/TypeScript/Vite portal, Tailwind components, account/loan/calculator/KYC/outcome pages and secure session/binary clients. |
| qa/ | Independent financial oracles and decision tables, decision/KYC/loan/account browser journeys, HTTP and PostgreSQL invariants. |
| postman/ | Pinned local Postman CLI; collections arrive in the API testing phase. |
| scripts/ | Setup, lifecycle and verification helpers. |
| documentation/ | Plans, architecture, setup, API inventory, traceability and real results. |

Next action: configure/review the intended GitHub destination and verify the core CI candidate; graph implementation follows the documented entry gate. Human manual execution and acceptance of the Phase 9 pack remain pending. Independent QA expands with each module. Neo4j, visual workflows and advisory ML follow the verified core. [ADR 0005](documentation/architecture/adr-0005-versioned-synthetic-decisions.md) defines assessment/version/recovery contracts. [ADR 0004](documentation/architecture/adr-0004-controlled-synthetic-kyc.md) defines controlled evidence and provider boundaries. [ADR 0002](documentation/architecture/adr-0002-phased-loan-submission.md) records the interim submission boundary; [ADR 0003](documentation/architecture/adr-0003-versioned-financial-calculations.md) defines calculation authority, rounding and snapshot compatibility.

[The Phase 0 index](documentation/planning/00-phase-0.md) links all twenty planning deliverables: [requirements](documentation/planning/01-requirements.md), [domain/API proposal](documentation/planning/02-domain-design.md), [QA strategy](documentation/planning/03-qa-strategy.md), [delivery plan](documentation/planning/04-delivery-plan.md) and [architecture](documentation/planning/05-architecture.md). Those describe the planning baseline; [PROJECT_STATE.md](PROJECT_STATE.md), [the RTM](documentation/rtm/requirements-traceability.csv) and [CHANGELOG.md](CHANGELOG.md) record current progress. Partial evidence is explicitly distinguished from full requirement acceptance.

Lock files were tested on Windows/Python 3.13; Linux CI portability remains unverified. Docker, deployment, full business/POM suites and license selection remain later work. Public-page screenshots from the browser run are retained in ignored qa/reports/; they show the actual local interface.
