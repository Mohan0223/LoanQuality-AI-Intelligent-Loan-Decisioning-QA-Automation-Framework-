# Phase 1 verification record

Recorded **30 November 2026, Asia/Calcutta**. Target: local Windows foundation, application version **0.1.0**. This record covers initial connectivity and setup safety. No loan, authentication, business-rule, model, load or production security result is claimed.

## Observed results

The final `scripts/verify-phase1.ps1` invocation completed with exit code **0**.

| Check | Observed result | Evidence |
| --- | --- | --- |
| Backend tests | **18 passed**, no warnings in the final run: 14 HTTP/configuration/logging cases plus four setup-safety cases. | [HTML](../../backend/reports/phase1.html), [JUnit](../../backend/reports/junit.xml), [health cases](../../backend/tests/test_health.py), [setup cases](../../backend/tests/test_setup_safety.py). |
| Backend static checks | Ruff lint and format passed; strict MyPy passed across nine Python source files. | Reproducible [verification command](../../scripts/verify-phase1.ps1) and [configuration](../../backend/pyproject.toml). |
| Frontend | TypeScript check and Vite production build passed. | [Build configuration](../../frontend/package.json); generated `frontend/dist/` is ignored. |
| Independent QA | **Five passed**, no warnings in the final run: three real HTTP checks plus two Edge browser checks. | [HTML](../../qa/reports/phase1.html), [JUnit](../../qa/reports/junit.xml), [HTTP cases](../../qa/tests/smoke/test_foundation.py), [browser cases](../../qa/tests/smoke/test_frontend.py). |
| Dependency consistency | `pip check` succeeded in both isolated environments. | Same verification script; hash-locked Python requirements and npm locks. |
| PostgreSQL setup/retry | Real PostgreSQL 18.6 started; cluster identity and generated connection targets checked. Development and test roles connected only to their intended project databases; both cross-database connections were denied. | [Bootstrap implementation](../../scripts/bootstrap_local.py) and successful setup output. No business schema applied. |
| Query timeout diagnostic | Configured pool reported `statement_timeout=3s`; `SELECT pg_sleep(5)` was cancelled with SQLSTATE `57014` after approximately 3.008 seconds. | Read-only diagnostic performed against the local pool. This is a server-statement limit, not an overall readiness deadline or performance benchmark. |
| API tools | Local Postman CLI reported **1.95.0**. | [Pinned tooling](../../postman/package.json) and local executable version check. No Postman collection has been executed yet. |
| Git/privacy boundaries | Local `main` repository initialized. Credentials, database files, virtual environments, dependencies and raw reports are ignored. | `.gitignore` and scoped `git check-ignore`; no commit, remote or push performed. |

Backend and QA suites are distinct: **23 tests total**, with no cross-suite double counting. Browser failure handling uses an intentionally intercepted readiness failure; real connectivity is checked separately in the other browser case and HTTP readiness check.

## Requirement evidence scope

The following RTM rows are **PARTIAL**, not accepted in full:

| Requirement | What was observed | What remains |
| --- | --- | --- |
| FR-QA-002 | Independently installed browser checks run over the frontend URL. | Full POM, data/session fixtures, reporting hooks and business journeys. |
| FR-QA-003 | Three deployed HTTP contracts checked with HTTPX. | Authentication, business endpoints, complete OpenAPI contracts, Postman/Newman suites. |
| FR-QA-004 | Genuine PostgreSQL readiness, identity and role-connection isolation checks. | Migrations, business constraints, persisted decisions, rollback and concurrency suites. |
| FR-QA-007 | Actual HTML/JUnit artifacts plus local lint/type/build checks. | CI-enforced gates, wider coverage metrics and Allure integration. |
| FR-OPS-001 | Validated local settings, locked environments, live/ready/version endpoints. | Remaining environment profiles and deployment configuration. |
| FR-OPS-003 | Updated project state, setup guide, API inventory and observed-results record. | Ongoing module documentation, academic assets and full evidence-backed project report. |
| NFR-008 | QA runs in its own environment without backend imports. | Seeded business data, parallel isolation and complete required-suite accounting. |
| NFR-012 | Selected dependencies installed with locks; local startup and build identified. | Clean-machine replay, migrations and CI portability verification. |

RTM `PARTIAL` is a requirement-level progress status. Individual executed tests still use their actual PASSED result. `PARTIAL_NOT_ACCEPTED` does not contribute to full requirement acceptance. Unimplemented scenarios remain `PLANNED`/`NOT_RUN`; planned case identifiers do not imply executable cases.

## Scope limits and continuation

- GitHub account connection and repository destination remain unresolved. The local repository is ready; remote setup is not claimed complete.
- Desktop Postman is not installed by this project; the verified project-local CLI supplies the Phase 1 API tooling.
- Docker and Neo4j remain deferred until required. Existing PostgreSQL installation/service settings were preserved; this project uses its own data directory and port.
- Browser verification used installed Edge. This does not establish Firefox/WebKit coverage or the future cross-browser release gate.
- Lock files were resolved and tested on Windows/Python 3.13. Linux CI, coverage percentages, security scans and load objectives remain unverified.
- Generated raw reports are local artifacts, not committed portfolio results. This summary records observed results and links to artifacts while they exist locally.
- Phase 2 introduces reviewed database models and Alembic migrations. Phase 3 implements authentication; no user account or secret session has been provisioned yet.

Run the application and verification using [the setup guide](../environment/phase-1-setup.md). Local services require explicit startup after a restart; a previous passing run does not mean services are currently running.
