# Phase14 core reviewer screens

Status: **implemented and browser-verified locally**, updated24 December2026. This covers core Officer/Analyst and administrative configuration UI, not the advanced visual workflow or a complete evidence-fulfillment system.

## Screens and behavior

Authorized Officers/Analysts with `review:read_assigned` receive an **Assigned reviews** navigation entry. `/reviews` shows only current assignments, with status filtering, ten-row pagination, loading/error/empty states and explicit reload. `/reviews/{id}` loads fresh detail and private history before mounting actionable forms. It checks the two reads' application revisions and asks for reload if they disagree.

The case shows the original synthetic assessment, policy version, mock score/income, frozen declared debt, payment, projected DTI and KYC used. Reviewers can add a private comment, internal evidence-request record or nonbinding approve/reject recommendation under the specific permission. History uses twenty-row pagination and plain escaped React text. Requests are explicitly labeled internal: they do not notify an applicant, reopen KYC or create an upload task.

Final resolution is a separate form requiring a current scoped override grant, an explicit outcome choice, mandatory private reason and confirmation checkbox. Authority expiry is checked locally for presentation and rechecked authoritatively by the server. Every fresh read resets confirmation. A reviewer cannot gain final authority by choosing a recommendation. Closed reviews retain their evidence/history and hide write controls.

Applicant `/applications/{id}` now displays **Manual review outcome** using only the public API projection. The original **Synthetic assessment** remains visible separately. Staff reasons, grant references and private events are not copied into the applicant UI. Approve/reject is an educational disposition, not a credit offer or disbursement.

Administrators with grant capability now use `/review-assignments` for metadata-only open-case discovery, eligible staff selection and separately confirmed assignment/grant/revocation. Captured reviewer/grant identities protect UI writes from changed current configuration. The screen excludes applicant facts/private notes and does not authorize underwriting. See [administration verification](../testing/core-review-administration-verification.md). No standing reviewer, administrator or override grant is created by the application.

## Freshness and failed writes

Review detail/history live in component memory rather than a reusable query cache. A fresh load clears previous private content; identity/case changes remount the workspace; focus and explicit reload recheck assignment. A failed read hides private content and forms. These are bounded UI controls, not instant push-based revocation of already displayed information.

Writes send the loaded revision in `If-Match` and never automatically retry. A stale or uncertain write clears the actionable snapshot and asks the reviewer to reload/check history. A confirmed write followed by a failed refresh is treated as saved with another read required. The generic request layer also refuses automatic unsafe-request replay after session recovery. Busy guards prevent repeated clicks; final confirmation is reset after refresh or input changes. Private text has no application-managed persistent storage and disables form autocomplete.

## Files and verification

- [Review pages](../../frontend/src/pages/ReviewPages.tsx): queue, current case, event forms/history and final confirmation.
- [Review client](../../frontend/src/services/reviews.ts): typed wrappers around assigned review reads/writes; administrative assignment/grant controls remain API-only.
- [Applicant detail](../../frontend/src/pages/LoanPages.tsx): separate public manual outcome and preserved automatic assessment.
- [Portal routes/navigation](../../frontend/src/Portal.tsx): role/capability gates for both direct routes and sidebar.
- [Review page object](../../qa/pages/reviews.py) and [browser cases](../../qa/tests/frontend/test_review_pages.py): independent multi-role journeys and committed-response fault injection.

From project-root PowerShell, with the existing local database running:

```powershell
& './scripts/verify-phase10.ps1'
```

The historical verifier name now covers the complete current UI: frontend type/build checks, QA formatting/lint,25 report/evidence checks,44 positive Edge cases, and a separately verified intentional diagnostic failure/artifact gate. It starts/stops its own test API/Vite processes. To build only, run `npm.cmd run build` from `frontend`, not from the project root. See [execution evidence](../testing/core-review-ui-verification.md).

Next: controlled applicant evidence-request delivery/fulfillment, remaining core audit/notification/release work, then hosted verification and human acceptance. Neo4j stays deferred. No full accessibility, new mobile, other-browser or production-readiness acceptance is claimed here.
