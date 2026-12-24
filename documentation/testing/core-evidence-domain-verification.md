# Controlled evidence-request domain verification

Date:24 December2026. Status: **LOCAL DOMAIN STEP VERIFIED; DELIVERY/FULFILLMENT INCOMPLETE**.

This preserves the initial domain-only snapshot. Subsequent [delivery verification](core-evidence-delivery-verification.md) records migration0009 and the connected persistence/API/local-mail adapters. Statements below about absent runtime adapters describe this earlier step.

Implemented [pure request rules](../../backend/app/services/review_evidence_domain.py) and [95 focused cases](../../backend/tests/test_review_evidence_domain.py), extending [ADR0006](../architecture/adr-0006-assigned-manual-resolution.md). No database, route, notification template, dependency or frontend changed. The module is not yet connected to runtime operations. The previous full integration run remains a [historical snapshot](core-review-administration-verification.md).

Publication requires active verified assigned Officer/Analyst staff with both read/comment capabilities, an open unresolved original MANUAL_REVIEW outcome, matching application revision and an unpublished evidence-request event from the same application/decision/policy. The category comes from server facts; actor, expiry and category cannot be supplied as command authority. Explicit public instruction is separate from private event text, which is absent from this contract. Strict models reject extras, coercion, untrimmed/control/format text and invalid intervals. No override grant is granted or consumed; the existing approval guard remains unchanged.

Publication proposes one revision increase and a1–168 hour interval, default72. Effective status uses CANCELLED, then CLOSED for a nonmanual application, then EXPIRED on the exclusive expiry boundary, otherwise OPEN. Cancellation of an open request advances once; a fresh repeated cancellation preserves the original actor/time with no increment. Stale/expired/closed changes conflict. Source-event reuse is denied even after expiry. The public allowlist excludes actor, source event, application and original assessment references. Public serialization intentionally contains the explicit public instruction; hidden `repr` is not serialization redaction.

From `backend` in PowerShell, the final checks were:

```powershell
& '.venv/Scripts/python.exe' -m ruff check app tests migrations
& '.venv/Scripts/python.exe' -m ruff format --check app tests migrations
& '.venv/Scripts/python.exe' -m mypy app tests
& '.venv/Scripts/python.exe' -m pytest tests/test_review_evidence_domain.py tests/test_manual_review.py -q -W error -o 'cache_dir=D:/Automated Loan Decisioning QA Framework/.local/pytest-evidence-domain-cache' --basetemp='D:/Automated Loan Decisioning QA Framework/.local/pytest-evidence-domain-temp-final3' --junitxml=reports/core-evidence-domain.xml --html=reports/core-evidence-domain.html --self-contained-html
```

Observed: **144 passed in0.27 seconds**, zero failures/errors/skips/warnings. This includes95 new request cases and the same49 existing resolution cases; these counts are not additive to earlier suite totals. Ruff lint passed, all92 files were formatted, and strict MyPy passed83 source files. JUnit/HTML remain ignored local artifacts; [aggregate metadata](core-evidence-domain-results.json) records their hashes and exact scope. Initial checks found formatting issues, a deprecated instance metadata lookup and a static frozen-assignment test mismatch; these were corrected before the final clean run.

Coverage includes all five synthetic categories, both staff roles, assignment/account/capability denial, self-review, original event scope/kind/uniqueness, stale/closed state, bounded instructions/expiry, cancellation replay and target mismatch, explicit public field equality, aware clock boundaries and immutable inputs. These pure checks cannot establish HTTP ownership, database races/rollback/privileges or mail behavior. Persistence must recheck live identity and facts under coordinated user/application locks, enforce unique source-event binding and one-way cancellation, and atomically write revision/audit/intent. Mail must dispatch after commit with no private notes. Owner-scoped read authorization and uncertain-write UI recovery still need integration tests.

Nine separate manual-workbook regression checks passed in0.51 seconds. Canonical CSV/workbook validation passed, retaining130 NOT_RUN human cases and84 requirements (59 PARTIAL/25 PLANNED); only the derived RTM workbook was rebuilt with the added domain-evidence link. A bounded JWT-shape scan of the two new HTML/XML reports found zero matches. Loopback ports8001/5173/55432 were observed closed.

No database was started or mutated for this step. No new full backend, HTTP, SQL or browser regression was claimed. New review work remains local; hosted run51329527154 tested older source `de92f7b`. Neo4j remains deferred.
