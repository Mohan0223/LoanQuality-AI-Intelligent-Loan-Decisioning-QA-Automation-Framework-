# Phase 5 execution record

Executed **5 December 2026, Asia/Calcutta**, on the existing Windows/Python 3.13/PostgreSQL 18/Node 24 environment. This record concerns synthetic loan management and the prior account regression. It does not establish production readiness or acceptance of the full lending platform.

## Final observed results

| Check | Actual final result | Retained artifacts |
| --- | --- | --- |
| Backend | **150 passed**, 0 failed/errors/skipped; 47.917 seconds in JUnit. Includes the prior 95 and 55 new loan cases: 28 lifecycle/API cases, 25 boundary cases and 2 committed concurrency cases. | `backend/reports/phase5-backend.html`, `.xml` |
| Independent PostgreSQL | **26 passed**, 0 failed/errors/skipped; 2.073 seconds. | `qa/reports/phase5-database.html`, `.xml` |
| Independent live HTTP | **12 passed**, 0 failed/errors/skipped; 3.548 seconds. Six existing auth cases, three new loan/grant cases and three health cases. | `qa/reports/phase5-auth-http.html`, `.xml` |
| Independent Edge browser | **23 passed**, 0 failed/errors/skipped; 73.688 seconds. Thirteen account, three loan, five session/error and two smoke cases. | `qa/reports/phase5-browser.html`, `.xml` |
| Frontend | TypeScript/Vite production build passed; installed pinned npm dependency graph passed `npm ls --all`. No Phase 5 package added. | Local command results; generated `frontend/dist/`. |
| Python | Both `pip check` runs passed. Backend Ruff lint/format passed (46 files); strict MyPy passed (42 source files). Scoped independent account/loan QA and runner lint/format passed (12 files). | Local command results. |
| Migrations | Both databases at **0003_loan_management (head)**; both drift checks reported no new upgrade operations. | Local current/check command results. No new downgrade/rebuild execution. |

**211 distinct passing cases** across the four final suites. Development repetitions and the separately reported targeted cases are excluded from this total. HTML/JUnit files are genuine generated outputs and ignored by Git; this reviewed record remains in source.

`scripts/verify-phase5.ps1` completed with exit code 0 with the initial 125-case backend suite plus SQL/HTTP/browser checks. A coverage review then added 25 exact data-boundary cases, and the entire backend suite, lint/format and strict types were rerun successfully, producing the final 150-case artifacts above. The scoped QA lint/format checks were also executed and added to the verifier. A final frontend build passed after safe error-copy refinements. The current verifier includes these additional cases/checks for future runs.

## Loan evidence

[Backend loan tests](../../backend/tests/test_loans.py) execute real PostgreSQL-backed HTTP contracts with rollback-isolated fixtures. They exercise:

- Current five-product catalog; a non-mutating absent profile; saved profile and loan revisions; stale writes without overwriting data.
- Full draft/validation/recorded submission/withdrawal, original response/ETag replay after withdrawal, frozen profile inputs and retained 255-character withdrawal reason without general-audit echo.
- Wrong money types, non-finite/exponent/negative/extra-precision values, invalid dates/ages, forbidden status/owner/revision/rate/verification mass assignment, product bounds and archived-product rejection.
- Incomplete draft validation with no submission effect, terminal mutation rejection, staff-role denial, cross-owner detail/history/update denial, required revision/key headers, CSRF and scoped search/pagination.

[The 25 boundary cases](../../backend/tests/test_loan_boundaries.py) verify both response and persisted data. They cover ages 17/18/75/76 using the current UTC date, amounts immediately below/at global minimum and at/above maximum, tenure 5/6/360/361, declared score 299/300/900/901, and zero/NUMERIC(18,2) maximum/overflow for each financial field. Failed writes retain the old value and revision. Global amount/tenure tests use a draft without a product; narrower current-product limits have separate tests. Zero income and a score below the catalog's declared minimum remain valid input rather than a fabricated eligibility decision.

[The two committed concurrency cases](../../backend/tests/test_loan_concurrency.py) use a barrier, separate sessions and distinct PostgreSQL backend PIDs. Same actor/scope/key draft creation and submission each return one first result and one identical replay. SQL assertions establish one application/profile/financial row, one scoped idempotency result and one corresponding history/audit effect. Workers commit separately; these are not two calls inside one rollback transaction. Cleanup validates the live isolated database and targets the exact generated owner/email.

[Independent HTTP loan tests](../../qa/tests/auth/test_loans.py) import no backend services/models. They register/verify/sign in through the owned runtime-role API, save real inputs, validate, submit/replay, withdraw and compare history. Stale revisions, JSON floats, status injection and search injection leave saved state intact. A separate runtime connection proves UPDATE/DELETE on saved idempotency records is denied, even with a false WHERE predicate.

[Independent browser loan tests](../../qa/tests/frontend/test_loan_pages.py) verify:

1. Current catalog, all five editor steps, exact decimal amount, completeness check, terms, recorded SUBMITTED response with `assessment_available=false`, frozen detail, withdrawal reason/history, actual Overview link and persisted SQL amount/status.
2. A 390-pixel-wide partial draft saved, reloaded, resumed, filtered and continued with zero income and an unverified declared score of 599; no page-wide horizontal overflow.
3. An online/reconnect event preserves unsaved financial fields and wizard position. A second tab updates the shared profile; the first tab's next save rebases both profile fields and revision, so a later edit preserves the other tab's change.

The full existing account suite also passed after shared auth/CSRF dependency extraction and request-header changes. The QA directory remains independent of backend source imports; it uses configured HTTP targets, Playwright and guarded SQL connections.

## Failures, fixes and retained evidence

These earlier outcomes are not passes:

- The first live HTTP run occurred while PostgreSQL was stopped: **2 passed, 1 failed, 9 setup errors**. The project cluster was restarted without reset. The next HTTP run passed all 12; the runner now waits for database readiness as well as a test-environment identity. Failed files are `qa/reports/phase5-auth-http-failed-database-stopped.*`.
- The first concurrency run had **2 connection failures** before setup. Once connected, a run had **1 passed, 1 failed** because an assertion compared UTC and PostgreSQL session-offset timestamp strings. The instants matched. Final persisted timestamp comparison parses these instants; concurrent replay payloads still require exact equality. Initial and connected reports remain `backend/reports/phase5-loan-concurrency.*` and `phase5-loan-concurrency-connected.*`; the corrected focused run passed 2.
- The first new browser run had **3 failures** because wrapping select labels also included option text in their accessible names. Explicit concise labels fixed the dropdown controls. The failed targeted report is retained under `phase5-browser-targeted-failed-6dbb0d43f4194e7d9cfc47a31d484352.*`. The next targeted run passed 3, and the full browser run passed 23.
- Static checks during development found import sorting and long lines, which were corrected in the changed files. A broad root lint invocation also surfaced existing long SQL/setup strings outside this change. Final strict backend and scoped QA checks are the checks claimed above; no all-repository formatting claim is made.

A read-only review identified stale shared-profile overwrite, repeated archived-product selection blocking wizard progression, and editor unmount on reconnect. The implementation was corrected before the passing browser run. Product IDs are sent only when changed; saved profile fields and revision are rebased together; reconnect does not replace a mounted editor with a loading state. The last two behaviors have direct browser regression evidence; archived-product submit rejection has backend evidence. No full active-product lifecycle race stress claim is made.

## Isolation, artifacts and cleanup

The wrappers own the API on 8001 and Vite on 5173, use an ephemeral in-memory test signing/rate scope, reject occupied ports and validate the test environment. They terminate only their own child processes. Both ports were confirmed free after the gate. Persistent development/test signing keys and database credentials were preserved.

Rollback tests retain no domain records. Committed API/browser/concurrency cleanup validates the live allowlisted database and deletes only generated accounts and their loan/auth children. Final runtime-role checks found **zero users, applicants, loans, financial profiles, status-history rows, idempotency rows, session families, refresh/account tokens and notifications in both databases**. Each retained five roles, 25 permissions and five products. Existing anonymous audit metadata and HMAC rate buckets remain intentionally. No broad reset, standing account, schema deletion or credential rotation occurred.

The browser captured actual `qa/reports/phase5-products.png` plus public sign-in/component/mobile images under Phase 5 names, preserving Phase 4 evidence. The catalog image was visually inspected and contains no entered private form data. These screenshots are supporting evidence, not visual-regression acceptance. A bounded scan of 22 Phase 5 HTML/XML artifacts found no configured database URLs/passwords/signing/mail keys, known fixture passwords or JWT-shaped strings. This is not a general secret-detection audit. Private ignored mail captures deliberately carry local verification/reset tokens.

## Traceability and remaining work

The [RTM](../rtm/requirements-traceability.csv) contains **84 rows: 36 PARTIAL and 48 PLANNED**. Phase 5 adds scoped evidence for owner/role authorization, product snapshots and FR-LOAN-001 through FR-LOAN-007, and extends current-catalog evidence. No requirement is marked fully accepted: calculated previews, full decision states/explanations, file evidence, download summaries, review races and other broader criteria remain incomplete.

The current transition boundary is DRAFT to SUBMITTED or WITHDRAWN, and SUBMITTED to WITHDRAWN. Submission records data without starting assessment. See [ADR 0002](../architecture/adr-0002-phased-loan-submission.md) and [the implementation guide](../loans/phase-5-loan-management.md). Financial calculations are Phase 6; uploads/mock KYC Phase 7; risk/decision execution Phase 8. Full product administration, assigned staff access, notifications, graph/workflow/ML, CI, deployment, performance and coverage targets remain future work.

Only installed Edge on Windows was tested. Other browsers, full accessibility/screen-reader conformance, production security/load, long-running concurrency stress, retention operations and Linux CI are unverified. Internal route navigation does not block unsaved edits; save before leaving. A full page reload discards in-memory idempotent retry references, so inspect persisted applications before creating another operation. No new destructive migration rehearsal was performed.
