# Phase 11 independent API and PostgreSQL QA

Phase 11 extends the existing real HTTP/SQL baseline with nine live contract cases, four transaction/schema cases, a chained Postman collection and a Newman runner that exports only reviewed report fields. The API remains the same 49-operation synthetic application; no application code, schema, migration or Python package pin changed.

## Layers and files

- `qa/clients/api.py`: reusable CSRF/Origin/revision/idempotency-aware requests and synthetic account/draft/KYC setup. Business tests no longer import helpers from other test modules.
- `qa/fixtures/http.py`: shared HTTP target context manager and Pytest fixture. It verifies the owned test API, exact database/user/host/port and isolated mailbox before scoped cleanup.
- `qa/fixtures/accounts.py`: private per-process random credentials shared by independent QA helpers; no permanent default account.
- `qa/fixtures/sql.py`: parameterized disabled-user fixture; the caller explicitly controls commit/rollback.
- `qa/tests/auth/test_contracts.py`: live OpenAPI reference/operation checks, correlation/envelopes, pagination boundaries and invalid-write atomicity.
- `qa/tests/database/test_transactions.py`: two-connection visibility, savepoint rollback, committed optimistic revision checks, migration head and immutable decision triggers.
- `qa/sql/phase11-exploration.sql`: read-only joins, aggregates, CTE/window functions, subquery, index/view catalogs and EXPLAIN examples.
- `postman/phase11.collection.json`: 27 actual requests in nine execution folders; generated reproducibly by `postman/build_collection.py`.
- `postman/test.environment.json`: blank private values and a loopback base URL; no credential/cookie export.
- `postman/coverage.json`: implemented versus aggregated versus future module mapping. Empty placeholder requests do not pretend to test workflows/review/ML/dashboard/audit/notifications.
- `qa/newman/run.py`: private fixture setup, in-memory stdin transfer, final API-to-database uniqueness check and unconditional owned-fixture cleanup.
- `postman/run.cjs`, `report.cjs`, `report.test.cjs`: actual Newman execution, allowlisted JSON/HTML/JUnit output and seven negative/privacy reporter checks.
- `scripts/run_auth_tests.py`, `run_database_tests.py`, `verify-phase11.ps1`: process ownership, independent interpreter, fail-closed report checks and reproducible gate.

QA imports HTTPX/Psycopg and its own client/oracle modules, never the backend services/models. The runner uses the backend interpreter only to own the test API and pass private process configuration; the actual tests and fixture provisioning run with `qa/.venv`.

## Run the verified target

Use the existing locked local setup. `npm ci` must run in `postman`, whose lockfile now includes Newman6.2.3 and explicit transitive overrides. Do not run an unreviewed collection with these private fixtures.

```powershell
& './scripts/setup-local.ps1' -PythonExe 'D:/Anaconda/python.exe'
Push-Location postman
npm.cmd ci --ignore-scripts --cache '../.local/npm-cache'
Pop-Location
& './scripts/verify-phase11.ps1'
```

The verifier runs 59 HTTP cases, 30 SQL cases, the positive Newman journey, its separately expected failure probe, seven Node reporter tests, 16 earlier framework/evidence checks, workbook validation and a critical-level npm audit. Both existing database heads/drift checks were also verified for the phase. PostgreSQL must already be running; ports8001 must be free. The API runner owns and stops only its own process and selects the isolated test runtime role. No frontend/browser is required.

```powershell
# Run individual layers with distinct retained phase reports.
& 'backend/.venv/Scripts/python.exe' scripts/run_auth_tests.py --report-label phase11-auth-http
& 'backend/.venv/Scripts/python.exe' scripts/run_database_tests.py --report-label phase11-database
& 'backend/.venv/Scripts/python.exe' scripts/run_auth_tests.py --newman
# Deliberate negative reporting check; expected exit1, not a passing API case.
& 'backend/.venv/Scripts/python.exe' scripts/run_auth_tests.py --newman --probe
node --test postman/report.test.cjs
```

Direct Pytest against independently running services is supported from `qa`, with private test DB URLs and `AUTH_API_BASE_URL=http://127.0.0.1:8001`, `API_BASE_URL=http://127.0.0.1:8001`, `API_EXPECTED_ENV=test` and the guarded test mailbox set in the process environment. Keep secrets out of commands/history. Example selection after configuring those values:

```powershell
& './.venv/Scripts/python.exe' -m pytest -c pytest.ini tests/auth/test_contracts.py -m contract
& './.venv/Scripts/python.exe' -m pytest -c pytest.ini tests/database/test_transactions.py
```

For standalone Postman inspection import the collection and blank environment template; use only the isolated test origin and private generated fixtures. The reproducible runner prepares verified accounts, generated KYC evidence and a complete owned draft before running the collection. Importing the JSON alone does not provision that fixture. Running arbitrary partial folders can break the intentional request chain. The Postman GUI itself was not exercised.

## Collection and authentication contracts

The chain checks real process/database identity; obtains CSRF; logs in verified applicant A; reads its principal/own user and denies administrative listing; tests product pagination; creates/replays/reads an owned draft; rejects status mass assignment; filters owned history; reads verified KYC/document metadata; submits and replays an approved mock assessment; rotates/logs out; denies the old principal; logs in B and denies A's loan/KYC; finally logs out B.

The API uses HttpOnly cookies rather than bearer credentials in response bodies. Newman retains its cookie jar only in memory; login/refresh `csrf_token` extraction supplies matching `X-CSRF-Token`, and all writes retain trusted Origin. Blank `access_token`/`refresh_token` template variables are deliberately unused: do not invent token extraction that contradicts this API. Request IDs, generated keys and synthetic IDs are runtime values, not permanent examples.

Postman scripts check expected status, a basic JSON-object schema, required selected fields, role/identity, bound page size, effective KYC status, replay headers and deep object equality. HTTP150 assertions cover27 requests in the final positive run; these are not150 independent test journeys or full JSON Schema validation for49 operations. A six-second response budget is a functional timeout check, not a measured performance SLO or load test. The separate OpenAPI3.1 test checks49 unique operations and local reference resolution; it is not exhaustive response-schema validation.

The Python fixture layer supplies independent private mail verification and unchanged generated documents. Binary upload forgery/size/expiry/provider controls, policy publication/simulation/replay, staff grants, auth concurrency and financial oracles remain in the existing Python HTTP suite. No future endpoint was added merely to fill a collection folder.

## Privacy, results and CI contract

Never use Newman's raw JSON reporter, environment/cookie export or verbose request logging for the authenticated journey: they can retain credentials/cookies/payloads. The programmatic runner passes values over stdin, suppresses raw process output and serializes only reviewed request names/paths, numeric status/time, assertion names/outcomes and safe runtime error classifications. It does not serialize request headers/bodies, response bodies, cookie jars or raw error messages. HTML/XML escape names. Private values in the environment template stay blank.

Positive artifacts are `qa/reports/phase11-newman.{json,html,xml}`; probe artifacts have `-probe` and failed archives have unique suffixes. Python suites retain their own HTML/JUnit. Required empty/skipped/inconsistent reports cannot satisfy the runner gate. The intentional probe adds one specifically named wrong-status assertion, must exit1, and is checked as the sole failed assertion. It is excluded from application pass counts. Seven reporter tests reject empty/no-assertion/request/runtime failures and check literal escaping/private-object omission.

The PowerShell gate can be called by a future CI job, with its nonzero exit preserved. Live CI, repository secrets/remote access, publishing/uploading reports and hosted Postman execution are not configured or claimed here. Before sharing reports, review their scope and bounded secret scan; private local mailbox files remain excluded.

## SQL meaning and limits

The original26 SQL cases cover keys, normalization, foreign/unique/CHECK constraints, monetary precision/NaN, published product periods/immutability and runtime privilege denial. Four new cases add:

1. A second connection cannot see an uncommitted disabled user; rollback removes it completely.
2. A savepoint's duplicate role grant rolls back only the nested work, preserving the outer user insert until the fixture rollback.
3. Two connections read the same committed profile revision; one revision-qualified write commits and the stale write affects zero rows. This is a deterministic stale-writer sequence, not simultaneous stress. Exact fixture identity cleanup removes only its committed rows.
4. The current migration head and three published/completed decision immutability triggers remain present.

The read-only teaching SQL explains INNER/LEFT/RIGHT/FULL OUTER joins, GROUP BY/HAVING, a CTE/windowed latest-version query, NOT EXISTS, index/view catalogs and an EXPLAIN plan. No persistent view is created. An index's existence or one EXPLAIN plan is not measured workload performance. Backup/restore, proposed RPO/RTO and blank-database recovery remain later operational work. Existing committed auth/decision concurrency cases and the fresh independent stale-write checks are reported separately.

## Tooling dependency limitation

The initial Newman tree reported20 npm advisory entries, including one critical. Compatible exact overrides for Handlebars, Lodash, Underscore, Flatted, qs, semver and node-forge reduced the observed tree to **zero critical, five high and five moderate entries**. These entries include transitive/meta dependencies; they are not ten separately discovered application defects. No force downgrade or unverified major replacement was applied.

**The remaining legacy development-tool findings are unresolved.** Newman is limited here to reviewed trusted local v2.1 collections against loopback synthetic services; this is not acceptance for production or untrusted collections. Official [Postman documentation](https://learning.postman.com/docs/reference/newman-cli/command-line-integration-with-newman/) states that Newman is legacy and will not receive updates, and points to the newer Postman CLI. The existing Postman CLI pin is retained, but migration to it is not falsely reported as executed Newman work. The gate's audit threshold is explicitly critical; it still prints/reports lower-severity findings, and broader release/security acceptance remains pending.

See [Phase 11 verification](phase-11-verification.md) for actual runs, initial harness failures, residual advisories and final cleanup.
