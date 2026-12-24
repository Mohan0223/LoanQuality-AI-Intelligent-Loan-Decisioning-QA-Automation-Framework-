# Change log

## 2026-12-24 - Supplemental review fulfillment domain (local)

- Added strict owner-bound upload and assigned-staff acceptance preflight, retaining original assessment/KYC references. Enforced one immutable submission per request, synthetic category/subject, finite size/quota and retained content.
- Added exact latest-claim/proof binding, revision and bounded lease/freshness checks, UTC normalization, explicit private acceptance reasons and rejection of closed/expired/cancelled/stale operations. Acceptance does not change the loan outcome or KYC revision.
- Added183 focused cases;327 scoped new/adjacent cases passed with warnings as errors. Ruff99 files/MyPy89 source files passed. ADR0007 records the required persistence/fenced-provider/HTTP/retention work; no migration, API, provider operation or UI was enabled.

## 2026-12-24 - Supplemental fulfillment persistence (local)

- Added migration0010 with separate submission, verification claim/result and acceptance records. Source references, hashes/categories, size/revision/lease/status checks and unique request/submission bindings are persisted.
- Added immutable submission/acceptance triggers and runtime grants limited to SELECT/INSERT plus verification finalization fields. Both local databases upgraded; six migration/setup safety cases and strict MyPy passed. Upload/provider/acceptance HTTP adapters remain pending.

- Added the first owner upload adapter at `/loans/{application_id}/evidence-requests/{request_id}/submission`; it authenticates before stream consumption, validates exact synthetic bytes, encrypts the supplement and advances one revision. Provider verification and staff acceptance remain separate.
- Added `/loans/{application_id}/evidence-requests/{request_id}/verification`; it rechecks encrypted content integrity under lock and records a bounded local `EXACT_SYNTHETIC_MATCH` verification result. It changes no KYC or loan outcome; staff acceptance remains pending.

## 2026-12-24 - Controlled evidence-request delivery (local)

- Added migration0009 with immutable public requests, unique source-event and composite application/category binding, bounded validity/cancellation checks and runtime updates restricted to cancellation columns. Both catalogs upgraded with clean drift checks; earlier migrations preserved.
- Added four operations (63 total): assigned publication/cancellation and staff/owner-paginated reads. Fresh quoted revisions, live roles/capabilities, CSRF/Origin, scoped existence masking and fixed-code denial audits are enforced. Public fields explicitly exclude staff/source/private-event data.
- Added encrypted REVIEW_EVIDENCE_REQUEST local file-mail after commit. Pending cancellation clears ciphertext; bounded retry/dedup remains intact. Leased/delivered mail cannot be recalled and directs recipients to current status.
- Passed772 backend,63 independent HTTP,32 independent SQL and25 framework cases; static/drift checks passed. Final reads found all25 checked state tables empty with references/base capabilities preserved; local services stopped. No dependency/reset/frontend change. Upload/fresh-verification acceptance, request UI and hosted/human acceptance remain pending.

## 2026-12-24 - Controlled evidence-request domain (local)

- Added strict immutable publication/cancellation commands and server-fact contexts. Publication requires assigned active verified staff with read/comment capabilities, a fresh manual-review revision and an unpublished evidence-request event from the original assessment.
- Added explicit public instructions, source-derived synthetic categories, 1–168 hour validity and a public allowlist excluding staff/source identifiers. Cancellation advances once; a fresh repeated cancellation retains the first actor/time. Expired/closed requests cannot be changed.
- Added95 focused cases; all144 new/adjacent resolution cases passed with warnings treated as errors. Backend Ruff92 files/MyPy83 source files passed. No migration, route, delivery, UI or KYC change; persistence and controlled fulfillment remain pending.

## 2026-12-24 - Administrative review configuration (local)

- Added a role-gated administrative assignment screen with open-case references, eligible staff selection, explicit replacement/grant/revocation confirmations and reload after uncertain writes. The page loads as a separate bundle.
- Added two narrowly projected administrative metadata endpoints (59 total operations), excluding applicant financial facts/private notes and filtering ineligible/self/case-owner staff.
- Added optional current-reviewer/current-grant identity conditions to writes; UI always supplies them. Existing clients retain omitted-field behavior. A committed concurrent reissue case checks one winner.
- Added16 focused API cases and two administrator browser journeys; reused setup through a shared QA flow. Schema/dependencies unchanged; evidence fulfillment and hosted/human acceptance remain pending.

## 2026-12-23 - Reviewer and applicant outcome screens (local)

- Added role-gated assigned queue/current-review screens, typed clients, private event/history forms and separately confirmed final resolution with current scoped override checks. Applicant detail now shows the public manual outcome alongside original assessment.
- Fresh reads gate all actions; failed/uncertain writes require reload/history review, private data is hidden on failed reads and unsafe requests are never automatically replayed. Confirmation resets on new reads/input changes.
- Corrected ambiguous select accessible names found by the initial browser run. The final verifier passed the build,25 framework checks and42 Edge cases, plus its separate intentional diagnostic/artifact gate. Five new browser journeys include committed-response loss and revoked authority.
- No backend/schema/dependency change. Administrative assignment UI, controlled evidence fulfillment, hosted verification and human/core acceptance remain pending; the review screenshot is synthetic, private and ignored.

## 2026-12-23 - Assigned review events (local)

- Added migration0008 with immutable private review events, kind-specific shape/revision constraints, timeline index and SELECT/INSERT-only runtime grants; both databases upgraded with clean drift checks.
- Registered assigned-only event history and revision-bound writes for comments, internal evidence requests and nonbinding recommendations. Writes recheck specific permissions and atomically store event/revision/redacted audit without changing the outcome or notifying applicants.
- Verified 31 focused event cases, two committed races and61 independent HTTP cases with all three event types. Updated OpenAPI inventory to57 operations and isolated event cleanup/reset guards.
- Staff/applicant screens and controlled evidence fulfillment remain pending; internal requests do not reopen KYC or establish verified evidence. No standing grant or graph implementation was added.

## 2026-12-23 - Core review HTTP integration (local)

- Registered six assigned/admin review endpoints with strict bodies, live role/assignment/grant checks, bound CSRF/Origin, no-store responses, fixed-code denial audit and quoted revision enforcement.
- Added allowlisted public manual resolution to applicant detail/list/decision reads while preserving original assessments and historical replay. Local notification delivery starts after the resolution commit.
- Verified 29 focused API cases and 61 independent live HTTP cases, including two new synthetic multi-role approve/reject journeys without backend imports. Updated the OpenAPI contract inventory to 55 operations and guarded review fixture cleanup.
- Review events, staff screens, applicant field rendering and a new hosted run remain pending. Schema stays 0007; no dependency, standing grant or graph implementation was added.

## 2026-12-23 - Core review persistence and transaction verification (local)

- Applied migration 0007 to both local databases: separate review assignment, scoped grant and immutable resolution tables, one-way revocation and bounded runtime grants; expanded the encrypted notification outbox with a public local review-outcome template.
- Added live-authority service operations and atomic resolution/status/history/audit/intent writes, preserving original automatic evidence. Tested audit rollback, delivery failure/retry/deduplication and six committed concurrency/runtime cases.
- Full backend gate passed 557 cases; independent SQL passed 30; lint/type/dependency and both drift checks passed. Fixed an initial Alembic naming error and a runtime document-lock privilege mismatch before the final gate. Both databases retain 31 application tables, reference catalogs and no fixture accounts/loans/grants.
- Review HTTP/UI integration, new hosted verification and human/core acceptance remain pending. No schema reset, credential rotation, standing grant or graph implementation.

## 2026-12-23 - Core manual-review domain foundation (local)

- Added strict resolution commands and pure guards for assigned active/verified reviewers, scoped expiring/revocable override grants, original decision/policy/version references and current KYC for approval.
- Verified 49 focused cases and backend Ruff/strict MyPy checks. Initial Pytest startup rejected a relative cache path; absolute cache path passed.
- Added ADR 0006 covering append-only resolution, atomic history/audit/notification, future API/privacy contracts and remaining migration/concurrency/UI verification. No endpoint, migration, standing grant or hosted success is claimed for this step.

## 2026-12-23 ? Approved publication and verified hosted core CI

- Published the reviewed source after explicit approval; first run51282564737 failed during a fresh dependency install before tests. The owner approved the CI correction and necessary follow-ups.
- Pinned/hash-locked the existing pip26.3/setuptools84.2.1 tool versions, preserved prior application pins, added a setup dependency-closure regression and verified a clean pip25.3 install. Source commitfdd7c67 passed hosted core run51285631480.
- Verified aggregate artifact:491 backend,59 HTTP,30 SQL,27 Newman request and37 Edge cases; zero failures/errors/skips in required positive reports. Reporter/framework checks and intentional negative probes passed their gates; schema checks and owned PostgreSQL17.12 shutdown succeeded.
- Downloaded/inspected the614-byte summary-only artifact; raw authenticated reports/runtime data were not uploaded. Downloaded ignored logs had zero JWT-shaped matches. Legacy npm critical0/high5/moderate5 and human/core acceptance limitations remain documented.
- Updated scoped CI/RTM evidence without whole-requirement acceptance. All130 human cases remain NOT_RUN and26 graph cases remain planned; Neo4j is not installed. Evidence-only narrative updates are separate from tested source provenance.

## 2026-12-23 ? Phase12 design and core CI preflight, not graph completion

- Reviewed the original Levels1?2-before-infrastructure requirement and documented the open core/CI acceptance gate; no Neo4j server/driver, graph migration, worker or endpoint was installed/enabled/tested.
- Prepared seven-node graph, namespace/ownership/constraint/query and reliable outbox/version/recovery contracts. Added26 NOT_RUN graph case designs; current manual pack130, prior104-case baseline preserved. Graph requirement stays PLANNED/NOT_RUN; RTM totals57 partial/27 planned.
- Added a full-SHA-pinned hosted Windows CI candidate, isolated backend verifier and count/hash-only exporter with seven negative/privacy tests. Hosted PostgreSQL17 compatibility remains unverified; local baseline remains18. The owner supplied a public empty repository; origin and initial local commit are prepared and write dry run passed. Automatic approval review blocked the push pending explicit approval of public full-source publication; no source was pushed or CI dispatched.
- Locally passed490 backend cases, backend static/types,25 framework checks, actionlint1.7.12 and PowerShell syntax validation. Corrected Phase10 verifier success exit propagation after the strict intentional-probe checks; validated its tail against retained probe evidence without claiming another browser run.
- Live CI needs the repository destination; core review/release/human acceptance and legacy tooling advisory limitations remain open. No whole requirement accepted.

## 2026-12-23 ? Phase 11 independent API, PostgreSQL and Newman QA

- Extracted reusable CSRF/revision-aware HTTP clients and guarded fixture contexts; removed API cross-test helper imports and replaced fixed authentication fixture passwords with private per-process values.
- Passed59 HTTP cases (nine new contract cases),30 SQL cases (four new transaction/schema checks), and27 chained Newman requests/150 assertions. Safe report tests7 and prior framework rechecks16 pass; the separate probe has exactly one expected failure. Both database drift checks and nine read-only SQL result sets passed.
- Added editable v2.1 collection/blank environment, explicit future-module coverage, cookie/CSRF chaining, private stdin fixture provisioning and allowlisted JSON/HTML/JUnit reports; no raw authenticated request/response/cookie export.
- Added pinned Newman6.2.3 and compatible exact transitive overrides: audit critical findings reduced1 to0; high5/moderate5 remain unresolved legacy development-tool limitations. No application, schema, Python or frontend pin changed; no production/security/CI acceptance claimed.
- Preserved failed SQL/Newman harness reports, repaired exact parameter binding/collection chaining and removed one proven disabled SQL fixture only. Final owned fixtures are zero, catalogs/keys preserved and local services stopped. Bounded31-artifact scan found no known credential/JWT matches.
- RTM remains57 partial/27 planned;104 human cases NOT_RUN. Next roadmap phase12, subject to documented core readiness and manual-review dependencies.

## 2026-12-23 ? Phase 10 browser framework and resumed verification

- Expanded independent Playwright configuration, session browser/function contexts, account/loan/KYC/calculator/history/details page objects and reusable synthetic flows; removed cross-test helper imports and replaced fixed browser credentials with private per-process values. No application/schema/package-pin changes.
- Added manual-review routing, owner-denial, fresh-context absence and persisted browser replay checks:37 distinct UI cases. Final Edge37 passed; Chromium/Firefox/WebKit3 each passed readiness and session-isolation samples,46 browser executions total. Full other-engine regression remains pending.
- Sixteen report/manual-evidence checks pass; scoped Ruff, frontend build, QA pip and workbook validation pass. Required empty/skipped/inconsistent reports fail closed. Public diagnostic probe intentionally exits1 and retains reviewed screenshot/trace/video; business auth traces are disabled.
- Preserved initial runner/expectation failures, corrected the diagnostic session guard, and retained the December16 interrupted Firefox run. December23 cleanup removed one exact proven synthetic fixture/session/mail record before guarded zero-fixture handoff. Catalogs/keys remain intact; owned services are stopped.
- Bounded scan of119 artifacts found no known secret/JWT matches;33 QA files inspected without backend imports. RTM57 partial/27 planned; all104 human cases NOT_RUN. Next: Phase11 API and Database Testing. Human acceptance, manual resolution, parallel business execution, Allure and CI remain pending.

## 2026-12-16 ? Phase 9 manual QA pack and agent exploration

- Added 104 planned NOT_RUN human cases, four exploration charters, an empty human execution log, editable Excel test cases/defects/RTM and canonical CSV maintenance/validation. All 84 requirements map to real planned cases; broad charters are not complete acceptance coverage.
- Recorded actual agent-discovered BUG-09-001 (S4/P2): expired evidence incorrectly claimed content removal. Corrected both UI locations to Download unavailable; before/after captures and guarded metadata prove expiry blocking remains intact without claiming purge. Agent verification is explicit; human closure remains pending.
- Retained separate agent-guided journals with source fingerprints and scoped cleanup, plus an infrastructure-only aborted session. No automated/agent result was relabeled as human manual execution.
- Four affected KYC browser cases and nine evidence-validator tests pass; TypeScript/Vite, scoped Ruff and workbook checks pass. Retained the initial 3-pass/1-fail report-label harness failure and corrected the Phase 9 allowlists. Phase 8's 599-case baseline was not rerun.
- Verified clean owned fixture state, preserved catalogs/keys, free owned ports and a stopped project cluster. Bounded scan of 19 Phase 9 artifacts found no known secret/JWT matches. RTM: 55 partial, 29 planned; no whole requirement accepted. Next: Phase 10 Playwright automation.

## 2026-12-16 — Phase 8 synthetic risk and decision engine verified

- Added exact-ratio risk classification, maximum synthetic fraud indicators, mandatory data/KYC/fraud guards, typed bounded policy conditions, fixed initial decision priority and full rule/guard traces. No eval or client-written live assessment facts are accepted.
- Added immutable policy publication/checksums, server-controlled authors/effective intervals, hypothetical simulation and historical replay. Approval-bearing publications must retain compatible credit/DTI rejection guards; new versions do not rewrite earlier outcomes.
- Added five decision tables in additive 0005 and author-scoped policy keys in additive 0006. The portal uses a new synchronous submit-assessment endpoint with committed claims/checkpoints, bounded mock providers, one automatic outcome and explicit assigned recovery. Old record-only submission/replay remains preserved.
- Added private public-outcome/assessed-value views, honest mock-versus-declared input labels, technical-failure navigation and assessment-status filters. Manual resolution/work queues, real underwriting and outcome notifications remain pending.
- Full gate passed 490 backend, 26 independent SQL, 50 live HTTP and 33 Edge browser cases: 599 distinct cases. Build, lint, strict types, dependencies and both drift checks passed. A final status-filter adjustment passed another build and six affected browser rechecks, excluded from the distinct total.
- Retained subject-format/policy-scope and registration/verification quota failures. Expanded only the owned runner's ephemeral IP bucket isolation between cases; production and within-case limits remain intact. Three committed concurrency cases verified one execution, expired-claim fencing and actor revocation.
- Final checks preserve 28 tables, five roles, 25 permissions, five products and one checksum-checked seed policy in each database; no account/loan/KYC/decision fixtures remain. Ports are free and the project cluster is stopped with keys/data preserved. A bounded scan of 24 HTML/XML artifacts found no known secrets/JWTs. RTM: 54 partial, 30 planned; no whole requirement accepted. Phase 9 manual testing is next.

## 2026-12-13 — Phase 7 synthetic documents and mock KYC verified

- Added canonical synthetic PDF/PNG/JPEG templates, authentication-before-streaming raw uploads, strict metadata/content limits, encrypted private storage and authorized downloads. No real identity documents or arbitrary uploads are accepted.
- Added six KYC/control tables in additive migration 0004, case/evidence revisions, immutable completed results, durable replay, bounded mock-provider attempts, expiry, atomic duplicate-identity claims and finalization fences. Both databases have 23 application tables and clean drift checks; old loans/calculations/replays remain intact.
- Added the protected document/KYC portal, current evidence and paginated history, explicit uncertain-request recovery and provider retry. Fresh route-entry/status reads prevent cached or historical replay capabilities; confirmed writes followed by read failures require refresh without duplicate upload.
- Added guarded dry-run/apply retention of encrypted content while preserving hashes, metadata, history and audit. Credit/income/fraud/notification mock contracts are tested; KYC invokes identity only. Assessment and loan decisions remain unavailable.
- Full gate passed 388 backend, 26 independent SQL, 37 live HTTP and 30 Edge browser cases: 481 distinct cases. Build, lint, strict types, dependency and migration checks passed. Two committed concurrency cases verified identity-claim arbitration and provider-wait lock release/withdrawal fencing.
- Retained connection and test-mail-permission failure reports, repaired the exact local mailbox ACL and removed only two proven interrupted fixtures. Final checks found no retained account/loan/KYC fixtures, preserved reference catalogs, free owned ports and a stopped project cluster. A bounded scan of 28 HTML/XML reports found no known secrets/JWTs.
- RTM: 45 partial, 39 planned; no whole requirement acceptance. Phase 8 risk/decision execution is next. See the Phase 7 guide, ADR 0004 and verification record for exact scope and limits.

## 2026-12-06 — Phase 6 financial calculations verified

- Added versioned Decimal EMI, existing/projected DTI, declared-budget checks, amortization, remaining principal, upfront scenario fees and explicitly non-regulatory effective-cost estimates. Exact threshold comparisons use cross-products; zero income gives null ratios without an underwriting outcome.
- Added protected scenario/owned calculation APIs, calculator navigation and saved-application panels. The interface preserves decimal strings, clears stale previews and shows reconciled totals and potentially large final installments separately from formula estimates.
- New submission schema version 2 freezes the complete calculation/version/schedule in existing JSONB. Older submissions and original replay payloads remain unchanged; legacy readonly recomputation is labeled. Database head stays 0003; no package or migration added.
- Verified 229 backend, 26 independent SQL, 16 live HTTP and 26 Edge browser cases: 297 distinct cases. Independent rational cashflow/integer-cent oracles supplement examples, boundaries, schedule identities and IRR residual checks. Build/static/dependency checks passed.
- Fixed JSON autoflush persistence and decimal-string OpenAPI contracts. Isolated the owned test server's shared login counter between browser journeys after the larger suite reached the loopback limit; production and within-case limits remain intact. Retained failed reports and actual empty-calculator screenshots.
- RTM has 40 partial and 44 planned rows; broader requirement acceptance remains pending. Phase 7 document/mock KYC integrations are next; eligibility, payments and decision execution remain unimplemented.

## 2026-12-05 — Phase 5 staged loan management verified

- Added twelve product/profile/owned-loan APIs, shared authentication/CSRF dependencies, strict synthetic declared-data schemas, quoted revisions and durable scoped create/submit idempotency.
- Added current catalog, applicant profile, five-step saved/resumable drafts, actual lists/Overview, frozen submission details, validation, history and withdrawal. Submission records SUBMITTED with assessment unavailable; no financial estimate, verified evidence or decision is fabricated.
- Applied new revision 0003_loan_management to both databases with clean drift checks, applicant revisions, evidence/reason metadata and an append-only runtime idempotency table. Accepted migrations and private data/keys were preserved.
- Verified 150 backend, 26 independent SQL, 12 live HTTP and 23 Edge browser cases: 211 distinct cases. Added exact numeric/age boundaries and committed same-key concurrency checks. Frontend build, Python static/dependency checks and installed npm graph passed.
- Fixed dropdown accessible names, stale shared-profile overwrite, archived-product wizard progression and reconnect editor loss. Preserved failed-run reports and Phase 4 artifacts; recorded scoped evidence and actual catalog screenshots.
- RTM now has 36 partial and 48 planned rows; full requirement acceptance remains pending. Phase 6 financial calculations are next. See the Phase 5 guide/results and ADR 0002 for the interim submission boundary and later decision integration.

## 2026-12-02 — Phase 4 account portal verified

- Added pinned Tailwind 4.3.5/Vite integration and React Router 8.5.3 with reusable components, responsive navigation, account forms, profile/security, live status, component examples and administrator controls.
- Connected cookie authentication with in-memory CSRF, bounded GET recovery, cross-tab coordination, safe errors and identity/cache isolation. Unsafe writes are not automatically replayed.
- Added empty-refresh and Retry-After CORS integration fixes; repaired mobile focus restoration and a stale profile-response identity race.
- Verified 95 backend, 26 SQL, 9 live HTTP and 20 Edge browser cases, plus strict frontend build/types, Python checks and both database drift checks. Retained failed-run artifacts and actual public screenshots.
- Recorded bounded contrast/secret-artifact checks and scoped RTM evidence. Loan management is next in Phase 5; no loan statistics, production security, coverage target or full accessibility conformance is claimed.

## 2026-11-30 — Phase 3 authentication APIs verified

- Added registration, verification/recovery, login/logout, password/profile and administrator APIs with Argon2id, strict JWT checks, HttpOnly cookies, CSRF/Origin protection and current database permissions.
- Implemented rotating refresh families, durable replay revocation, shared attempt counters and revocation on password/status/role changes.
- Added encrypted notification outbox, private simulated mail capture, bounded leased retries and optional interactive administrator bootstrap; no standing account was created.
- Applied revision 0002_authentication to both databases with runtime grants and clean drift checks; generated separate private development/test keys without rotating existing credentials.
- Verified 94 backend, 26 independent SQL and 9 live HTTP cases, including simultaneous refresh replay. Added current API/authentication guides, scoped RTM evidence and retained earlier failure artifacts.
- Frontend account forms and design system are next in Phase 4. New-revision downgrade, production security/load, Linux CI and lending outcomes remain unverified.

## 2026-11-30 — Phase 2 PostgreSQL foundation verified

- Added fourteen typed models and revision 0001_initial_schema, with named constraints/indexes, protected published products and temporal version exclusions.
- Separated migration/runtime ownership, restricted audit/history mutations, and preserved original generated credentials during local-role upgrades.
- Added idempotent synthetic seeds: five roles, 25 permissions and five products; no user accounts or passwords.
- Verified 27 backend, 26 independent PostgreSQL and three live HTTP cases; both drift checks and controlled test rollback/rebuild passed. Retained earlier runner-error evidence and fixed Windows temp/cache isolation.
- Added database guide, migration history, results and scoped RTM evidence. Authentication and business APIs remain unimplemented; GitHub remote remains pending.

## 2026-11-30 — Phase 1 local foundation verified

- Created separate backend/QA Python environments with hash locks; pinned React/Vite and local Postman CLI with npm locks.
- Configured project-only PostgreSQL, isolated development/test roles, ignored random credentials and retry/identity/interpreter guards.
- Added FastAPI health/version, scoped CORS, sanitized logs and a React connection/error/retry view.
- Verified 18 backend and five independent HTTP/Edge tests, frontend build, lint/format, strict types and dependency consistency. Saved genuine HTML/JUnit artifacts and a scoped results record.
- Updated setup, API inventory, state and RTM partial evidence. GitHub remote awaits connection/destination; schema, authentication, CI and loan features remain unimplemented.

## 2026-11-29 — Phase 0 planning baseline prepared for review

- Added business, functional and non-functional requirement proposals and a five-role permission matrix.
- Added architecture, financial/decision/state design, initial ER/API proposals and an independent QA strategy.
- Added a charter, WBS, risks, dependencies, estimated schedule, acceptance criteria and traceability planning.
- Proposed moving the sample schedule's graph work after core Levels 1–2 verification to protect the core QA contribution.
- Initialized project-state and planning-verification records. No application implementation, dependency installation, migration, deployment or application test result is included in this release entry.

Owner review has not yet occurred. Subsequent baseline changes must identify affected requirement IDs, tests, interfaces and data migration implications.
