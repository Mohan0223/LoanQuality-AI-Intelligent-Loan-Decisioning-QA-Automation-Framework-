# Core review UI verification

Date:23 December2026. Status: **LOCAL REVIEWER/APPLICANT UI VERIFIED; HOSTED/HUMAN ACCEPTANCE PENDING**.

Implemented [reviewer pages](../frontend/phase-14-assigned-reviews.md), typed clients, role-gated navigation/direct routes and the applicant public manual-outcome card. No backend service, schema, endpoint, dependency or persistent credential changed in this UI step. Schema remains0008 with32 application tables and57 operations.

This is the preserved first UI-step snapshot. The subsequent [administrative configuration record](core-review-administration-verification.md) adds the administrator screen and metadata APIs; earlier pending-admin statements below retain their historical scope.

## Actual results

`scripts/verify-phase10.ps1` exited0 after:

| Gate | Observed result |
| --- | --- |
| TypeScript/Vite build | Passed;2,366 modules transformed. |
| Scoped browser-framework lint/format | Passed;30 files formatted/checked. |
| Report/CI-mask/manual-evidence unit checks |25 passed. |
| Full current Edge browser regression | **42 passed in102.67 seconds**, zero failures/errors/skips. |
| Separate public diagnostic probe | One deliberate `INTENTIONAL_DIAGNOSTIC_PROBE` failure, exit1, zero errors; fresh screenshot/trace/video/context verified. Excluded from positive suite totals. |

The five new review cases are included in42. They verify real approve/reject with three private event kinds; a separate public applicant outcome with original assessment preserved; note isolation after account changes; stale revision followed by safe reload; reassignment removing previously visible notes; missing/revoked override authority; and lost committed event/final-response handling without automatic duplicate writes. The latter cases forward a real request to the server, then abort its browser response and inspect the committed database state.

The initial focused run had three failures and one pass: wrapped select labels included option text in their accessible names. Explicit select names corrected that issue. The four focused journeys then passed in23.10 seconds. An additional revoked-grant/uncertain-final case and confirmation-reset behavior were included before the final42-case gate. Earlier failures and their artifacts remain locally ignored; none is counted as final green evidence. A root-directory npm invocation also failed before build because that directory has no package.json; the correctly scoped build and final verifier both passed.

The real synthetic reviewer screen was captured at ignored `qa/reports/phase14-review-screen.png` and visually inspected for assessment facts, separate forms, confirmation and private history. This is agent visual inspection, not human manual execution or a complete accessibility audit. No new mobile/other-browser run is claimed for these screens.

## Evidence and limits

[Aggregate evidence](core-review-ui-results.json) records exact report counts/hashes, bounded source/fixture checks and lifecycle state without private note bodies or credentials. Raw HTML/XML, the authenticated synthetic screenshot and diagnostic artifacts remain ignored local files. Prior backend619/HTTP61/SQL31 results belong to [the event step](core-review-events-verification.md); those suites were not rerun as part of this frontend step.

The backend remains authoritative for roles, assignment, grants, KYC, immutable evidence and atomic writes. These pages do not grant themselves authority. Administrator assignment/grant UI and unassigned-case discovery, controlled evidence-request delivery/fulfillment, remaining core visibility/notifications, release/recovery and human acceptance are still open. New local review changes have not been pushed or tested by hosted CI. All130 human cases remain NOT_RUN and Neo4j remains deferred.

Final guarded reads confirmed zero rows in all24 checked account/application/processing/review tables in both databases, preserved five roles/25 permissions/five products/one policy and exact base permission mappings. The owned API, Vite and project PostgreSQL cluster are stopped with data/keys preserved. Four final HTML/XML reports had zero JWT-shaped matches in a bounded check, not a comprehensive secret audit. The synthetic screenshot is confirmed ignored by Git. RTM remains59 PARTIAL/25 PLANNED; no human execution was added.
