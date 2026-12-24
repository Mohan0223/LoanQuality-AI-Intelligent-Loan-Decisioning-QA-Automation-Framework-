# Core review persistence verification

Date: 23 December 2026. Status: **LOCAL MIGRATION AND SERVICE VERIFIED; HTTP/UI INTEGRATION PENDING**.

This is the preserved persistence-step snapshot. The subsequent [HTTP integration record](core-review-api-verification.md) documents six registered review routes and applicant public projections; pending-HTTP statements below describe the earlier step. Later complete gates refresh the shared core-backend report paths; this record preserves the captured historical counts/hash.

## Implemented behavior

[Migration 0007](../../backend/migrations/versions/0007_manual_review_scoped_manual_review_resolution.py) adds review assignments, scoped override grants and separate immutable resolutions. Both local databases are at `0007_manual_review`, with **31 application tables** plus Alembic's version table. Original decisions/execution snapshots and existing migrations are preserved. Notification templates now additionally allow REVIEW_OUTCOME.

[ReviewService](../../backend/app/services/reviews.py) implements administrator-controlled assignment, explicit replacement, 1–24 hour override issuance, grant reissue/revocation and assigned resolution. It checks live account/session/roles/permissions. Grant reissue revokes previous scope grants, and reassignment revokes prior application grants. No override is seeded. The underlying table permits only one-way grant revocation and rejects changes to its stored scope/expiry. Ordinary runtime roles cannot update/delete resolutions or change grant expiry.

Resolution locks the reviewer account and application, reloads assignment/grant/KYC facts, checks database wall time after lock waits and applies the [domain contract](../architecture/adr-0006-assigned-manual-resolution.md). It retains the automatic MANUAL_REVIEW decision and inserts a distinct final resolution while updating the application revision/status and appending public history, redacted audit and one deduplicated encrypted notification intent. The caller owns commit/rollback. No provider or mail delivery occurs inside the transaction.

The existing file-mail dispatcher accepts a closed, public REVIEW_OUTCOME payload containing only purpose, application/resolution IDs, outcome/public reason and expiry. It uses existing bounded claim/retry behavior, writes only local simulated mail and clears delivered ciphertext. A delivery failure leaves the committed resolution intact and intent pending. Internal review notes do not enter the mail or audit details. Submission and automatic-decision outcome intents remain separate unfinished work.

## Actual verification

| Check | Observed result |
| --- | --- |
| Full backend gate | **557 passed in 100.16 seconds**, zero failures/errors/skips. |
| New review cases within that total | 49 domain, 11 persistence/mail/authority cases and 6 committed concurrency/runtime cases. These counts are included in 557, not additional. |
| Independent PostgreSQL QA | **30 passed in 1.80 seconds**, zero failures/errors/skips, including current-head/five decision-review trigger checks. |
| Dependencies/static | `pip check` passed; backend Ruff lint/format passed 82 files; strict MyPy passed 74 source files; the two changed QA/helper files passed Ruff lint/format. |
| Schema drift | Both development and test: no new upgrade operations detected. |
| Final catalog/fixture reads | Both have 31 application tables, zero rows in all 23 checked account/application/processing/review state tables, five roles, 25 permissions, five products and one seed policy. No standing reviewer/admin/override remains. |

The concurrency checks use independent committed PostgreSQL connections. They verify one winner for simultaneous resolutions; rejection after a committed revocation, withdrawal or reassignment; and expiry during an actually observed PostgreSQL lock wait. Successful resolution was also committed through the real restricted `loanquality_test_runtime` login, followed by rejected direct mutation/deletion attempts. This is bounded race evidence, not exhaustive stress coverage.

An injected audit-insert failure rolls back resolution, application revision/status, history and notification effects. Mail failure/retry testing confirms the already committed resolution survives, one local capture is produced, repeated delivery is deduplicated and ciphertext is cleared.

The first test migration attempt failed because Alembic applied its check-constraint naming convention twice to an explicit drop name. PostgreSQL rolled back that attempt. Using `op.f` for the existing full constraint name corrected it; both upgrades and drift checks then passed. A focused runtime-role run exposed an unnecessary document `FOR UPDATE`; removing it preserved existing document privileges because application locks already coordinate all supported document writers. The final complete backend gate passed after this correction. Earlier failed/focused reports remain locally ignored rather than being counted as final green evidence.

## Reproduce

From the project root in PowerShell, start the existing local database with the normal setup command if it is stopped, then:

```powershell
& './scripts/migrate-database.ps1' -Environment test
& './scripts/migrate-database.ps1' -Environment development
& './scripts/verify-core-backend.ps1'
& 'backend/.venv/Scripts/python.exe' scripts/run_database_tests.py --report-label core-review-database
& './scripts/migrate-database.ps1' -Environment test -Action check
& './scripts/migrate-database.ps1' -Environment development -Action check
```

Reports: ignored `backend/reports/core-backend.html`/`.xml` and `qa/reports/core-review-database.html`/`.xml`. [Machine-readable evidence](core-review-persistence-results.json) preserves aggregate counts/report hashes and final database state, without raw reports or credentials.

A bounded scan of those four final report files found zero JWT-shaped values; this is not a comprehensive secret audit. The project-owned PostgreSQL cluster was stopped after final catalog/fixture reads, preserving data and credentials. RTM CSV and its derived workbook now record 59 PARTIAL and 25 PLANNED requirements; no whole requirement is accepted and no human execution result was added.

## Limits and next step

No review HTTP endpoint, queue/event API, CSRF adapter, staff screen or applicant public-resolution projection is registered yet. The service is intended for that next integration step. Existing applicant reads still describe their automatic decision; no public claim of a complete manual-resolution journey is made. No new API endpoint count is claimed.

This working-tree addition has not been pushed or verified by hosted CI. Earlier hosted run51329527154 is evidence only for its tested commit. No fresh empty-database rebuild or downgrade rehearsal was run, no schema reset occurred and no existing credentials were rotated. All 130 human cases remain NOT_RUN; core acceptance, release/recovery, legacy tooling advisories and graph implementation remain open.
