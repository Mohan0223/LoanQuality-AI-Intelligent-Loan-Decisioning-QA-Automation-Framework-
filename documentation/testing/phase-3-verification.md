# Phase 3 verification: authentication APIs

Executed **30 November 2026, Asia/Calcutta**, on the existing Windows/Python 3.13.12/PostgreSQL 18.6 setup. This record covers the account API phase. The React authentication interface is Phase 4 work; loan processing remains unimplemented.

## Final execution

From PowerShell at `D:/Automated Loan Decisioning QA Framework`, with the project PostgreSQL cluster running:

```powershell
& '.\scripts\verify-phase3.ps1'
```

| Check | Observed result | Evidence |
| --- | --- | --- |
| Backend suite | **94 passed**, including 36 authentication API cases, 24 cryptography/configuration cases, 6 mailbox cases, 1 committed concurrency case and 27 existing health/setup/database-guard cases. | [HTML](../../backend/reports/phase3.html), [JUnit](../../backend/reports/phase3.xml) |
| Independent PostgreSQL regression | **26 passed**, using separately installed QA and guarded rollback SQL fixtures. | [HTML](../../qa/reports/phase3-database.html), [JUnit](../../qa/reports/phase3-database.xml) |
| Independent live HTTP | **9 passed**: 6 authentication cases including simultaneous refresh, plus 3 health/version regressions. No backend imports. | [HTML](../../qa/reports/phase3-auth-http.html), [JUnit](../../qa/reports/phase3-auth-http.xml) |
| Static/dependency checks | Ruff lint and formatting passed; strict MyPy passed 35 source files; both environments' pip consistency checks passed. | Verifier terminal output; pinned and hashed backend locks. |
| Schema | Both databases at **0002_authentication (head)**; both Alembic drift checks reported no new operations. | Verifier output; [migration history](../database/migration-history.md). |

**129 distinct cases**, counting each final case once. Repeated development runs and earlier phase totals are not added again. Generated reports are genuine local artifacts, deliberately ignored by Git; these links work after execution and do not promise artifacts in a clean checkout. No failures or warnings appeared in the final verifier.

## What the cases establish

Registration validates privacy acceptance, normalized unique email/name, password length/confirmation and extra-field rejection. Password whitespace is preserved. Only Applicant is assigned publicly. Stored passwords are salted Argon2id hashes. Verification rejects expired, reused and wrong-purpose tokens; unverified login is denied. Recovery uses the same public success response for eligible and unknown accounts. Reset/change invalidate existing credentials; changing a password checks the current password first.

JWT checks reject altered signatures, expiration, missing claims, wrong issuer/audience/algorithm/purpose, invalid identities and security versions. Protected routes check current database account/session state and permissions. Owner profiles resist horizontal access and mass assignment. Administrator status/role changes revoke affected sessions; QA Engineer cannot invoke those controls. Validation/error envelopes omit input values. Authentication responses use no-store headers and access/refresh HttpOnly cookies.

Refresh replay is checked both through service transactions and independent real HTTP requests. Two simultaneous requests using the same old credential produced exactly one 200 and one 401; after both completed, the winning access credential was also rejected because replay revoked the family. Separate families can be logged out independently. Logout works with an expired access credential and a valid refresh credential.

CSRF cases cover missing/foreign Origin, absent/mismatched headers, a valid signed CSRF credential copied from another session, and recovery when a session loses its CSRF cookie. The recovery GET does not rotate the live family's database digest; protected writes remain blocked until a new login. The returned CSRF value matches the complete signed cookie.

The live forwarding-header case supplies three different `X-Forwarded-For` values and observes three separate email buckets but only one shared source-IP bucket. Both server launchers disable proxy-header trust for this direct loopback setup.

Mailbox checks demonstrate that file-delivery failure preserves committed registration and recovery data; due/backoff/attempt bounds apply; expired or malformed payloads are discarded; live leases are respected; stale workers cannot acknowledge another claim; replay creates one deterministic capture file. Resending during a provider write supersedes the old notification, clears its claim/ciphertext and invalidates its account token. A file already written by an in-flight provider cannot be recalled, but that credential is unusable.

## Isolation and retained evidence

Backend API tests commit savepoints inside a guarded outer PostgreSQL transaction which rolls back each fixture. The concurrency test uses two genuinely committed connections and finally removes only its generated UUID/email, child rows, request IDs and keyed rate buckets. The independent HTTP API uses **loanquality_test_runtime** on port 8001 with a temporary per-run JWT/HMAC key and separate test mail key. Its wrapper refuses an occupied port, checks test identity and stops only its owned process. Cleanup uses the test owner after checking actual database/server identity and scopes deletion to generated accounts and their capture files.

The owned QA server's JWT/HMAC key exists only in process memory and gives each regression run its own credential/rate scope. Persisted development/test keys are preserved. Starting the test server directly uses its persisted test key; the wrapper supplies its temporary override. Development rate limits remain shared across restarts. QA assertions compare response statuses outside request-building expressions so failed assertions do not expand password/token arguments.

Post-run inspection found **zero user accounts, session families, refresh tokens, account tokens and notifications in both databases**. Both retained 5 roles, 25 permissions and 5 products. Independent HTTP rate buckets and redacted audit metadata intentionally remain in test; those are not standing accounts or usable tokens. Development had no authentication test rows. No administrator was provisioned. The optional bootstrap CLI received help/static validation, not an actual interactive creation test.

Configured private key/URL values, the known synthetic test passwords and JWT-shaped strings were checked against Phase 3 reports and owned API logs without printing any values. The scan found no matches. This is a bounded artifact check, not proof against every form of secret disclosure. Raw account tokens exist intentionally in ignored private `.eml` captures for the simulated mail workflow.

Earlier evidence is retained rather than overwritten as success: `backend/reports/phase3-auth-first.*` records 33 passed/1 failed because cross-session CSRF returned 401 instead of the intended 403; `qa/reports/phase3-auth-http-first.*` records four fixture errors caused by an incorrect mailbox-root calculation. Both defects were fixed. Intermediate successful runs had fewer cases as missing-CSRF, concurrency and mailbox edge cases were added. A temporary relative pytest-cache path in an early mailbox/setup check caused a runner error; the final checks use absolute workspace cache/temp paths. The final table is the accepted run after these changes.

A later repeated HTTP run recorded 6 passed/3 failed because its shared IP login bucket had reached the real limit. `qa/reports/phase3-auth-http-rate-limit.*` retains that result with synthetic passwords redacted from assertion details. Per-run QA keys now isolate reruns, and request assertions were tightened before the final green execution. No development limit was relaxed and no rate/audit row was deleted to obtain the final result.

## Requirement scope and remaining limits

The RTM has **84 rows: 22 PARTIAL and 62 PLANNED/NOT_RUN**. All eight FR-AUTH rows and NFR-002/003 now link this scoped evidence. Prior storage/QA/setup evidence remains in [Phase 2](phase-2-verification.md). Full requirement acceptance is deliberately separate from this phase's API gate: applicant submission authorization, contact editing, the React account journey, broader permission scopes and later business APIs still need their own checks. Direct reset-token expiry and full recovery timing analysis are not independently measured by the current cases.

The final tests are local Windows/PostgreSQL checks. There is no coverage percentage, production penetration-test result, load target, accessibility result, CI/Linux execution, external SMTP result or lending outcome claim. Cookie Secure is disabled for loopback HTTP. The new revision's downgrade is guarded but **was not rehearsed in Phase 3**; the previous revision's test rebuild evidence remains historical. The optional reset rehearsal now refuses persisted rate/notification rows as well as other non-reference data; ordinary verification never resets the schema.

The test API was stopped automatically. At handoff the project database is stopped with data/keys/schema preserved. Restart using setup before verification. Next is **Phase 4: frontend design system, routing, layouts and forms**, using the verified APIs. See the [authentication guide](../authentication/phase-3-authentication.md) for exact commands, interfaces, file responsibilities and troubleshooting.
