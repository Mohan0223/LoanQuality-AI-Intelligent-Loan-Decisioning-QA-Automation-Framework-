# Core review HTTP integration verification

Date: 23 December 2026. Status: **LOCAL HTTP INTEGRATION VERIFIED; EVENTS/UI AND HOSTED VERIFICATION PENDING**.

This is the preserved six-route HTTP-step snapshot. The later [event record](core-review-events-verification.md) documents migration0008 and the event GET/POST APIs. Earlier pending-event statements below describe this snapshot; UI/evidence fulfillment remain pending.

## Implemented scope

[The review router](../../backend/app/api/reviews.py) registers assigned queue/detail, administrator assignment, override issue/revoke and final resolution. The application now exposes **55 operations**, six more than its earlier baseline. [The endpoint inventory](../api/endpoints.md) specifies exact bodies, roles, headers, errors and retry behavior. Schema remains `0007_manual_review` with 31 application tables; this step adds no dependency or migration.

New strict [HTTP schemas](../../backend/app/schemas/reviews.py) reject actor/grant/application/revision spoofing in resolution bodies. The route binds the application from the path, revision from quoted `If-Match`, and actor/grant/time from current server facts. Reads require current assigned Officer/Analyst capability. Writes use existing trusted-Origin and session-bound CSRF dependencies. Review success/error responses are no-store with correlation IDs. Operation-level authorization/not-found denials commit fixed-code audit records after rollback, without private request text.

The router delegates resolution to the already verified transactional service, commits it, then attempts local notification delivery. Delivery failure cannot undo the committed outcome. The HTTP response explicitly projects public resolution fields. Assigned detail can read the staff reason; applicant loan detail/list/decision reads receive only [the public projection](../../backend/app/services/review_projection.py). Original automatic assessments and historical submission response snapshots remain unchanged. Public list reads reject mismatched status/revision when composing a later resolution with an earlier application snapshot.

Review event/comment/evidence-request/recommendation routes and staff screens are not part of these six endpoints. The existing applicant screen has not yet been updated to render the new manual-resolution field.

## Executed checks

The focused [backend HTTP cases](../../backend/tests/test_review_api.py) passed **29 cases in 30.13 seconds**. They cover approve/reject, queue closure/status filters, private staff reads versus public output, unchanged historical replay, duplicate conflicts, unassigned/missing equivalence, base-role denial, rejection auditing, spoofed/invalid bodies, quoted/stale revisions, Origin/CSRF checks on all write routes, grant reissue/revocation/scope and bounded pagination.

The independent live HTTP suite passed **61 cases in 24.36 seconds**, zero failures/errors/skips. Its [two new review cases](../../qa/tests/auth/test_reviews.py) import no backend source. They create separate synthetic Officer, Administrator and Applicant accounts, configure fixture roles only through the guarded maintenance target, then exercise assignment, missing-grant denial, grant issue, real approve/reject, public privacy, duplicate conflict, immutable original evidence, historical replay and local delivered-intent state over HTTP/SQL. The API uses the real restricted runtime database login. Fixture teardown deletes only generated owners' loan/review children before staff accounts; test mail is removed by recipient scope.

Independent OpenAPI verification confirmed 55 unique operations and resolving references. The complete backend gate passed **586 cases in135.75 seconds**, zero failures/errors/skips. Its exact aggregate counts and report hashes are recorded in [machine-readable evidence](core-review-api-results.json); the 29 focused cases are included in that complete run and must not be added again. Backend lint/format/type/dependency gates and scoped QA/helper lint/format gates also passed.

## Reproduce

With the existing project-local PostgreSQL running, from project-root PowerShell:

```powershell
& './scripts/verify-core-backend.ps1'
& 'backend/.venv/Scripts/python.exe' scripts/run_auth_tests.py --report-label core-review-http
```

The HTTP runner starts its own test API at `127.0.0.1:8001` with an ephemeral signing/rate scope, requires the existing isolated PostgreSQL configuration and stops its owned process on exit. No persistent keys are rotated. Reports remain ignored in `backend/reports/core-backend.html`/`.xml` and `qa/reports/core-review-http.html`/`.xml`.

## Evidence limits and next step

The new review work remains local and has not run in hosted CI; published run51329527154 only certifies its original tested commit. No browser or Newman rerun is claimed for this API step, and no frontend source changed. Human execution stays NOT_RUN. The prior [persistence record](core-review-persistence-verification.md) preserves earlier migration, SQL, concurrency and runtime evidence separately.

Next: assigned comment/evidence-request/recommendation persistence/APIs, staff screens and applicant resolution rendering, then browser regression and new hosted verification. Broader audit visibility, submission/automatic-outcome intents, core acceptance, release/recovery and Neo4j remain open.

Final guarded reads found zero rows in all23 checked account/application/processing/review state tables in both databases, preserving five roles,25 permissions,five products and one policy. The owned API process and project PostgreSQL cluster are stopped; existing data/keys are preserved. A bounded scan of four final HTML/XML reports found zero JWT-shaped strings, not a comprehensive secret guarantee. RTM remains59 PARTIAL/25 PLANNED, with all130 human cases NOT_RUN.
