# Controlled evidence-request delivery verification

Date: 24 December 2026. Status: **VERIFIED LOCALLY; CONTROLLED FULFILLMENT INCOMPLETE**.

Phase14 now connects the [tested domain](core-evidence-domain-verification.md) to [transactional persistence](../../backend/app/services/review_evidence.py), [four HTTP operations](../../backend/app/api/review_evidence.py) and encrypted local file-mail. [Migration0009](../../backend/migrations/versions/0009_review_evidence_controlled_review_evidence_requests.py) is applied to both development/test databases. Each has33 application tables plus Alembic; the API inventory has63 operations. No dependency or frontend changed. Earlier applied migrations were preserved; no reset/downgrade rehearsal occurred.

Assigned active verified Officer/Analyst staff need both assigned-read and comment capabilities to publish/cancel under a fresh positive quoted `If-Match`. Publication binds an unpublished EVIDENCE_REQUEST event of the original application/decision/policy to a separately entered public instruction. The event's private text is never copied. Category/actor/expiry come from server facts. Defaults and boundaries remain72 hours and1–168 hours. The database independently enforces unique source publication, composite event/application/category binding, instruction/interval/cancellation checks and public-field immutability. Runtime updates are restricted to first cancellation's two columns; no DELETE privilege is granted.

Live user then application locks serialize requests with assignment, withdrawal and final resolution. Publication/cancellation atomically persist the request, application revision, redacted audit and encrypted intent changes. They leave application status, original decision/execution/replay and KYC revisions unchanged. Injected audit failures roll back publication and cancellation effects, including pending-mail suppression. Duplicate/stale/closed writes conflict; a fresh repeat cancellation preserves its original actor/time without another revision or audit. Missing/unassigned/request-owner targets are masked before public output. Denials retain only fixed codes/IDs.

Owners read only their own requests, including closed cases. Both read routes paginate default20/max100 in stable newest-first order. Public fields are exactly request ID, document category, explicit public instruction, derived status and creation/expiry/cancellation timestamps. Staff/source/assessment IDs and internal notes are excluded. Status precedence is CANCELLED, CLOSED when outside MANUAL_REVIEW, EXPIRED at expiry, otherwise OPEN. Responses are no-store with application ETags.

The closed REVIEW_EVIDENCE_REQUEST template is encrypted in the existing durable outbox, deduplicated per request/recipient and delivered only after commit to ignored local files. Retry/lease/attempt limits remain unchanged; successful delivery clears ciphertext. Pending cancellation marks its exact intent FAILED/REQUEST_CANCELLED and clears payload. A leased or already delivered message cannot be recalled; its plain-text body directs recipients to current request status. No external email or real provider is used.

| Verification | Observed final result |
| --- | --- |
| Complete backend gate | **772 passed in197.88s**, zero failures/errors/skips. Includes95 request-domain cases and41 request persistence/API/mail/concurrency cases; these are subsets, not additive totals. |
| Independent live HTTP, separate QA environment | **63 passed in24.25s**, including two new cancellation/withdrawal request-delivery journeys, public field equality, cross-owner/base-admin denial, local delivery, and unchanged KYC upload/verify capabilities. Target uses the real restricted runtime login; QA imports no backend application code. |
| Independent SQL | **32 passed in1.54s**, including new head/trigger, composite-source definition, constraints and table/column privilege checks. |
| Framework/evidence | **25 passed in0.87s**; nine included manual-workbook checks passed again in0.48s after RTM regeneration. Do not add the nine to the25. |
| Static/drift | Backend pip check, Ruff lint/format97 files, strict MyPy87 source files; six changed QA/runner files passed Ruff lint/format. Both model drift checks report no new upgrade operations. |
| Final state | Both catalogs at0009; all25 checked account/application/evidence/review state tables empty. Each retains five roles,25 permissions,five products,one policy and the exact base role-permission map. PostgreSQL stopped successfully; API/Vite/PostgreSQL ports8001/5173/55432 were observed closed. |

Commands from project-root PowerShell:

```powershell
& './scripts/migrate-database.ps1' -Environment test
& './scripts/migrate-database.ps1' -Environment development
& './scripts/migrate-database.ps1' -Environment test -Action check
& './scripts/migrate-database.ps1' -Environment development -Action check
& './scripts/verify-core-backend.ps1'
& 'backend/.venv/Scripts/python.exe' scripts/run_auth_tests.py --report-label core-evidence-http
& 'backend/.venv/Scripts/python.exe' scripts/run_database_tests.py --report-label core-evidence-database
& 'backend/.venv/Scripts/python.exe' -m pytest scripts/tests -q --junitxml=qa/reports/core-evidence-framework.xml
& 'backend/.venv/Scripts/python.exe' scripts/build_manual_workbooks.py
& './scripts/stop-local-database.ps1'
```

Pytest used fresh absolute cache/temp paths under ignored `.local`; these path-only options are omitted from the framework example. Backend/HTTP/SQL suites ran sequentially to avoid shared-database fixture interference. Initial focused checks found formatting/type-test issues and incorrect test-only KYC/withdrawal requests; those were corrected before the successful full gate. The generated migration was reviewed to create the referenced unique key before its composite foreign key and to add explicit checks, immutability and runtime grants.

[Aggregate metadata](core-evidence-delivery-results.json) records final counts/report/source hashes and guarded catalog observations. Raw JUnit/HTML remain ignored locally; none was uploaded. A bounded scan of the seven final XML/HTML reports found zero JWT-shaped strings. This is a bounded check, not a comprehensive secret audit. Prior verification records retain their original source/count/hash scopes; the shared core-backend report now reflects this run.

No new request UI, browser/build/Newman run or hosted CI success is claimed. The last published evidence commit remains8f82488; hosted run51329527154 tested older source de92f7b. This implementation is local and uncommitted. All130 human cases remain NOT_RUN; RTM stays84 requirements,59 PARTIAL/25 PLANNED, with no accepted whole requirement. Controlled upload/fresh-verification acceptance must be designed and tested before request fulfillment is enabled; existing MANUAL_REVIEW KYC writes remain closed and the original assessed-KYC revision approval guard is unchanged. Broader notifications/audit/release/human acceptance remain open. Neo4j implementation stays deferred.
