# Assigned review events verification

Date: 23 December 2026. Status: **LOCAL EVENT PERSISTENCE/API VERIFIED; UI AND EVIDENCE FULFILLMENT PENDING**.

This is the preserved event-step snapshot. The subsequent [UI record](core-review-ui-verification.md) documents reviewer screens and applicant public outcome rendering; pending-UI statements below describe the earlier step.

## Implemented behavior

[Migration0008](../../backend/migrations/versions/0008_review_events_append_only_assigned_review_events.py) adds append-only `review_events`, bringing both local databases to `0008_review_events` and32 application tables plus Alembic. It preserves all existing migrations and automatic/resolution evidence. Runtime roles receive SELECT/INSERT on events and no UPDATE/DELETE. An immutable-update trigger also protects stored event fields from maintenance-owner rewrites. Privileged fixture cleanup can delete only its generated test rows.

[Strict event inputs](../../backend/app/schemas/reviews.py) support:

| Kind | Required content | Additional permission |
| --- | --- | --- |
| COMMENT | Trimmed single-line private text,1–2000 characters | `review:comment_assigned` |
| EVIDENCE_REQUEST | Private context,10–2000 characters, and one existing synthetic `requested_document_type` | `review:comment_assigned` |
| RECOMMENDATION | Private context,10–2000 characters, and APPROVED/REJECTED `recommended_outcome` | `review:recommend_assigned` |

Every operation also requires a live active/verified Officer/Analyst, assigned-read permission and the current case assignment. Extra actor/application/time/revision fields, mixed event shapes, unknown categories and control/format characters are rejected. The service binds actor, original decision/policy references and time from current server facts. Recommendations do not require or imply final override authority.

`POST /api/v1/reviews/{application_id}/events` requires bound CSRF/Origin and a positive quoted `If-Match`. Only MANUAL_REVIEW accepts writes. In one caller-controlled transaction, [the service](../../backend/app/services/reviews.py) inserts the event, compare-and-sets the application revision and appends a fixed-code audit event without private text. No status change, new business decision, applicant timeline entry, notification intent or provider call is made. Unique application/next-revision constraints and existing reviewer-account/application locks prevent two effects at one revision. Audit failure rolls back event and revision together.

`GET /api/v1/reviews/{application_id}/events` returns current-assignee-only history, newest revision first, with page default1/page_size20 and maximum100. It returns application ETag/current revision. History includes prior assigned reviewers' events, preserving actor references after reassignment; the previous reviewer loses access. Closed cases remain readable by their current assignee but reject new events. All responses/errors are no-store with correlation IDs.

Private events never enter applicant detail/list/decision projections or mail. An event advances the application's public ETag/update time, so final resolution must read the latest revision. A stale retry conflicts instead of silently duplicating a note. An uncertain client should read history before retrying. Private event activity may advance a public revision, but its text is not exposed.

An evidence request here is an **internal record**, not an applicant notification, document upload task or reopened KYC flow. It does not make missing evidence verified or bypass the existing approval evidence guard. Applicant delivery, controlled fulfillment and review screens remain pending; FR-REV-001 is not fully accepted.

## Executed verification

- **31 focused event cases passed in11.71 seconds**, covering all kinds, permission removal, strict shapes, stale/closed writes, pagination, reassignment, privacy, audit rollback, database shape constraints and immutable text.
- **Two independent committed-session race cases passed in6.47 seconds**: event/event and event/final-resolution at one revision have one winner.
- **61 independent live HTTP cases passed in22.48 seconds**. The two existing review journeys now record all three event kinds before a final disposition, prove recommendations are nonbinding, check stale conflicts and read the stored private events through independent SQL. The application uses the real restricted runtime login; QA imports no backend source.
- Both database upgrades and model drift checks passed. The complete backend gate passed **619 cases in143.28 seconds**, and independent SQL passed **31 cases in1.76 seconds**, each with zero failures/errors/skips. Dependency checks, backend Ruff lint/format (89 files), strict MyPy (80 files) and scoped QA Ruff checks (four files) passed. Exact report hashes are recorded in [aggregate evidence](core-review-events-results.json); focused counts are subsets, not additional totals.

OpenAPI now has **57 operations** (the prior55 plus the event GET/POST). Existing review route behavior, original decision immutability and historical submission replay remain intact.

## Reproduce

From project-root PowerShell with the existing project-local database running:

```powershell
& './scripts/migrate-database.ps1' -Environment test
& './scripts/migrate-database.ps1' -Environment development
& './scripts/verify-core-backend.ps1'
& 'backend/.venv/Scripts/python.exe' scripts/run_auth_tests.py --report-label core-review-http
& 'backend/.venv/Scripts/python.exe' scripts/run_database_tests.py --report-label core-review-database
& './scripts/migrate-database.ps1' -Environment test -Action check
& './scripts/migrate-database.ps1' -Environment development -Action check
```

Reports remain ignored under backend/QA `reports`; aggregate documentation contains no private event bodies or credentials. Existing shared report names refresh on new complete gates; earlier verification records retain their historical counts/hash. No schema reset/downgrade, dependency upgrade, persistent-key rotation or standing reviewer grant was performed.

## Remaining work

Staff review screens and applicant manual-resolution rendering, controlled evidence-request delivery/fulfillment, browser and hosted verification, human/core acceptance and release/recovery remain pending. No frontend change or new browser/Newman run is claimed in this event step. Neo4j stays deferred. The new review code remains local; the prior published hosted CI snapshot does not certify it.

Final guarded reads confirmed zero rows in all24 checked account/application/processing/review state tables in both databases. Five roles,25 permissions,five products,one policy and the exact base role-permission mappings are preserved. The owned test API and PostgreSQL cluster are stopped. Six final HTML/XML reports had zero JWT-shaped matches in a bounded scan; this is not a comprehensive secret guarantee. RTM remains59 PARTIAL/25 PLANNED, with130 human cases NOT_RUN.
