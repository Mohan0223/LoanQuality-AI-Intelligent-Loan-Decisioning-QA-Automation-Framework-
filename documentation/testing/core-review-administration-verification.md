# Review administration verification

Date:24 December2026. Status: **LOCAL ADMINISTRATIVE API/UI VERIFIED; EVIDENCE FULFILLMENT AND HOSTED/HUMAN ACCEPTANCE PENDING**.

## Implemented scope

Administrators with `permission:grant` now have a **Review assignments** screen at `/review-assignments`. It lists open manual-review case references, lets the administrator select an eligible reviewer by name/email and uses separate confirmations for assignment/replacement, bounded override issue/reissue and revocation. No internal IDs need to be entered. The page is loaded on demand; other portal users do not load its configuration bundle.

Two metadata endpoints extend the operation inventory from57 to **59**:

- `GET /api/v1/reviews/administration/cases`: page1/page_size10 by default, maximum100, optional exact application UUID filter. Only open MANUAL_REVIEW applications with a corresponding automatic manual-review decision and no final resolution appear. Fields are application reference/revision, current assigned staff reference/name and current scoped-grant reference/expiry.
- `GET /api/v1/reviews/administration/cases/{application_id}/reviewers`: page1/page_size20 by default, maximum100. Only active verified Officers/Analysts with assigned-read capability qualify. The case owner and current grant administrator are excluded. Results contain eligible staff reference/name/email/roles, not applicant facts.

Both require current verified administrative grant capability. Applicant, Officer, Analyst and QA base roles are denied. Configuration responses contain no applicant profile, financial values, decision snapshots, documents, event bodies or resolution notes. A base administrator still cannot open the assigned-underwriting screen or make a final decision. The server rechecks eligibility, assignment, current session/capabilities and open case state on writes.

## Conditional writes and user intent

Assignment optionally accepts `expected_reviewer_id`; explicit null means unassigned. When supplied, a different current reviewer returns409 `review_configuration_conflict` before changing assignment or grants. `replace=true` is still required for actual replacement. The UI always supplies the captured reviewer identity and prevents a no-op replacement of the same reviewer.

Override issue optionally accepts `expected_grant_id`; explicit null means no currently valid grant. When supplied, a different active scoped grant returns409 before revocation/reissue. The UI always sends its captured grant identity. Reissue still revokes previous grants in the same application/reviewer scope; reassignment revokes previous application grants. Expired grants count as absent. Existing clients omitting the optional preconditions retain their earlier explicit administrative-write behavior. These identity checks are not a new administrative-history version or an application ETag.

Existing sorted administrator/target account locks and the application lock serialize writes. The new concurrent reissue check uses committed independent sessions: one request creates a successor grant and the stale contender conflicts. Revocation remains scoped to the grant ID in its path; revoking a superseded grant does not claim to revoke a newer one.

The UI clears confirmations on fresh reads, hides action forms after failed/uncertain writes and requires reload before another action. It never automatically retries a grant request after a lost response. Grant recipient and duration are shown separately from the reviewer-selection form; no recommendation or administrator role silently creates underwriting authority. No standing user or grant is seeded.

## Verification and fixes

The16 focused API cases passed in16.19 seconds, covering restricted metadata, exact field projection, directory exclusions, lost capability, closed/unknown cases, bounds and stale assignment/grant conditions. A new committed race is included in the complete backend gate. Independent HTTP review journeys now discover cases/staff and use explicit null preconditions for their initial assignment/grant.

Two browser cases cover configuration by visible labels, grant issue/revoke/reissue, base-admin underwriting denial, usable authority for the assigned reviewer, closed-case removal, stale grant conflict and an actually committed grant whose response is lost. The latter checks one request and the exact resulting grant count. Shared setup moved into `qa/flows/reviews.py` rather than importing one test module from another.

Initial verification harness issues were corrected before final gates: a missing async marker prevented the first API assertions from running; browser collection could not import a sibling test helper under the configured import mode; and a navigation helper wrongly waited for a review heading on an intentionally denied administrator route. The application correctly showed Access restricted at that point. Earlier failed/error reports remain ignored locally. Final counts and hashes are in [aggregate evidence](core-review-administration-results.json).

The first build crossed Vite's500kB entry warning threshold. The administrative page was split with React lazy/Suspense rather than increasing the warning limit. The final verifier rebuilds/type-checks the resulting chunks.

Final complete results: **636 backend cases in173.02 seconds**, **61 independent HTTP in23.54 seconds**, **31 independent SQL in1.74 seconds** and **44 positive Edge browser cases in116.85 seconds**, all with zero failures/errors/skips. Backend dependency/Ruff (90 files)/strict MyPy (81 files), scoped QA lint/format (33 files),25 framework/evidence checks and TypeScript/Vite build (2,368 modules) passed. The separate public diagnostic intentionally failed once with zero errors and its fresh artifact gate passed; it is excluded from44 positive cases. The two new admin browser cases are included in44, and16 API cases plus the new race are included in636.

The final build produced a496.91kB entry and7.72kB administrative lazy chunk without raising the warning limit. The actual synthetic administrator screen was captured and visually inspected at ignored `qa/reports/phase14-review-administration.png`; this is agent inspection, not human manual execution or full mobile/accessibility acceptance.

## Reproduce and limits

From project-root PowerShell with the existing project-local PostgreSQL running:

```powershell
& './scripts/verify-core-backend.ps1'
& 'backend/.venv/Scripts/python.exe' scripts/run_auth_tests.py --report-label core-review-http
& './scripts/verify-phase10.ps1'
```

Schema remains `0008_review_events`,32 application tables; no dependency or migration was added. Raw reports and the synthetic administrator screenshot stay ignored locally. New source remains unpublished and has no new hosted CI evidence. Controlled applicant evidence delivery/fulfillment, other core audit/notification/release gaps and human acceptance remain pending. All130 human cases remain NOT_RUN; Neo4j stays deferred.

Final guarded reads confirmed both databases at0008 with32 application tables, zero rows in all24 checked account/application/review state tables, preserved five roles/25 permissions/five products/one policy and exact base role-permission maps. Owned API/Vite/PostgreSQL processes are stopped and data/keys preserved. Ten final HTML/XML reports had zero JWT-shaped matches in a bounded scan, not a comprehensive secret audit. The synthetic screenshot is ignored by Git. RTM remains59 PARTIAL/25 PLANNED; all130 human cases remain NOT_RUN.

The final explicit PostgreSQL stop request reported that its recorded PID no longer existed. Subsequent pg_ctl status and socket checks confirmed the cluster was already down and55432/8001/5173 were closed. This was a verified stopped-state observation, not a successful stop-command claim; no broad process termination or PID-file deletion was used.
