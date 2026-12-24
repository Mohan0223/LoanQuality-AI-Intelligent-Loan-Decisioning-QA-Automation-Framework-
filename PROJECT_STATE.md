# Project state

Updated **24 December 2026 (Asia/Calcutta)**.

## Current phase

**Current phase: Phase14 supplemental fulfillment, domain step verified locally; runtime uploads remain disabled.** Strict upload/acceptance plans bind the live owner/current assignee, original assessment, requested category/subject and exact completed verification proof. One immutable submission per request, finite size/quota, retained content, latest claim/revision, bounded lease/freshness and private reason are checked. Acceptance records supporting evidence without changing KYC or the loan outcome. **183 new cases plus95 request/49 resolution cases passed (327 total)**; Ruff lint/format99 files and strict MyPy89 source files passed. See [verification](documentation/testing/core-fulfillment-domain-verification.md) and [ADR0007](documentation/architecture/adr-0007-supplemental-review-evidence.md). Persistence, provider operations, HTTP/UI and integration races remain pending.

Migration `0010_review_fulfillment` now persists separate submissions, verification claims/results and acceptances in both databases. Migration/setup safety regression passed6 cases and strict MyPy remains clean. The records are not wired to upload/provider/acceptance routes yet; the original KYC assessment and approval guard remain unchanged.

The first runtime adapters are now available as `POST /api/v1/loans/{application_id}/evidence-requests/{request_id}/submission` and `/verification`. Upload authenticates the owner before consuming the stream, checks an OPEN request and quoted revision, reuses exact synthetic-template validation, encrypts accepted bytes and advances the application revision once. Verification rechecks stored-content integrity under the application lock, records a bounded local exact-template result and advances once. Staff acceptance remains separate.

The preceding request-delivery integration passed **772 backend,63 independent HTTP,32 independent SQL and25 framework cases** with clean static/drift checks. It implements explicit public request publishing/cancellation, owner reads and encrypted local delivery. Those full-integration results remain a historical snapshot, not a rerun after this domain addition; see [delivery verification](documentation/testing/core-evidence-delivery-verification.md).

The previous administrative review integration remains locally verified: administrators discover open cases, select eligible staff and explicitly confirm assignment/grant/revocation. Its recorded results are **636 backend,61 independent HTTP,31 independent SQL and44 positive Edge cases**, plus25 framework checks and the separate expected diagnostic/artifact gate. These are historical full-integration counts, not a full rerun after the new domain addition. See [verification](documentation/testing/core-review-administration-verification.md) and [aggregate evidence](documentation/testing/core-review-administration-results.json).

Current inventory is66 operations, including17 review/request operations; migration `0010_review_fulfillment` is applied to both databases with36 application tables. Phase 14 implementation is complete; hosted CI and human acceptance are explicitly deferred by scope. The optional graph/Neo4j phase is skipped and remains deferred. No dependency changed. The preceding delivery check found all25 checked state tables empty with reference catalogs/base role-permission mappings preserved; this schema step added no fixture rows. API/Vite/PostgreSQL remain stopped. All130 human cases remain NOT_RUN.

Phase 15 advisory ML is now started at the design/data-contract gate. No ML dependency, model, prediction endpoint, or decision integration has been installed or enabled; see `documentation/ml/phase-15-plan.md`.

Phase 16 advanced QA is now started at the test-plan gate; see `documentation/testing/phase-16-plan.md`.

Phase 17 evidence/reporting scope is complete at the non-destructive contract gate. The summary exporter passed and recovery requirements are documented; destructive test-schema reset/restore rehearsal remains deferred pending explicit reset approval.

New review work remains local. Published CI run51329527154 tested `de92f7b`; final published evidence update is `8f82488`. No new hosted success is claimed. Prior verification records retain their original source/count scopes.

**Hosted core CI is verified; Phase12 graph design remains prepared and graph implementation is not started.** Source publication and necessary CI repairs were explicitly approved and pushed to the confirmed repository. [Run51285631480](https://github.com/Mohan0223/LoanQuality-AI-Intelligent-Loan-Decisioning-QA-Automation-Framework-/actions/runs/51285631480) passed on Windows2025, Python3.13.12, Node24.17.0 and PostgreSQL17.12 at source commitfdd7c67.

Verified uploaded aggregate metadata: **491 backend,59 HTTP,30 SQL,27 Newman request and37 Edge cases passed**, with zero failures/errors/skips in the required positive suites. Newman made150 assertions; its one negative probe and the one browser diagnostic failure were expected and excluded. Seven Node reporter checks,25 framework checks, schema drift gates, artifact export/upload and owned cluster shutdown passed. The artifact contains only count/hash `summary.json`, not raw authentication reports or private runtime files.

The first hosted run6e59ba6 failed before tests because fresh pip25.3 exposed excluded pip/setuptools tool dependencies. Explicit hash-locked pip26.3/setuptools84.2.1, one setup regression and clean-install verification corrected the bootstrap. Existing application pins were preserved. See [hosted evidence](documentation/testing/core-ci-verification.md) and [machine-readable counts](documentation/testing/core-ci-results.json).

The GitHub Actions prerequisite now has actual hosted evidence. Remaining human/core acceptance, minimal review/release dependencies and legacy Newman five-high/five-moderate findings remain open; this is not whole-platform acceptance. [Graph/outbox design](documentation/graph/phase-12-design.md) and26 planned graph cases are ready. All130 human cases remain NOT_RUN and FR-ADV-001 stays PLANNED/NOT_RUN. No Neo4j server/driver, graph migration or projection was installed/executed.

Next: implement controlled evidence upload/fresh-verification acceptance from ADR0006 while tracking the remaining [core readiness gaps](documentation/testing/core-readiness-before-graph.md) before substantial graph implementation. [The preflight record](documentation/testing/phase-12-preflight-verification.md) remains a historical design/local-check snapshot; the new CI record supersedes its previous pending-publication/hosted-status statements.

Read [the Phase 8 guide](documentation/decisions/phase-8-risk-and-decisions.md), [ADR 0005](documentation/architecture/adr-0005-versioned-synthetic-decisions.md) and [the verification record](documentation/testing/phase-8-verification.md) for exact contracts, commands, file purposes and limits. Earlier phase records remain preserved.

## Environment and source

- Workspace: D:/Automated Loan Decisioning QA Framework; Windows/PowerShell. Python 3.13.12 at D:/Anaconda/python.exe, Node 24.17.0/npm 11.13.0 and PostgreSQL 18.6. Separate backend/QA virtual environments retain hash locks.
- **No Phase 8 dependency was added or upgraded at that phase. Current CI bootstrap explicitly pins pip26.3/setuptools84.2.1 as development tools; prior application pins are preserved.** Both pip checks and the installed top-level npm graph passed. React/TypeScript/Vite, finance, HTTPX/Pillow and Playwright pins retain the Phase 7 baseline.
- Ignored .env/.local preserve database credentials and separate development/test signing/mail/document keys. QA runners use ephemeral signing/rate scopes without rotating persistent keys.
- GitHub origin is https://github.com/Mohan0223/LoanQuality-AI-Intelligent-Loan-Decisioning-QA-Automation-Framework-. The owner explicitly approved publication and necessary CI repairs; source is published. The first bootstrap failure is fixed and hosted run51285631480 passed at fdd7c67. Later evidence-only documentation updates are recorded separately from the tested source commit. No Site registration/publication, external email/provider call or deployment occurred. Synthetic data only.

## Database and authority

Both databases are at **0009_review_evidence (head)** with clean drift checks: **33 application tables** plus Alembic's version table. Revision0009 adds immutable public evidence requests bound to source event/application/category and permits only first cancellation through column-limited runtime updates. Earlier applied migrations were preserved; no reset/downgrade/rebuild was run.

- Cluster: 127.0.0.1:55432. Development owner/runtime: loanquality_migrator/loanquality_app; test owner/runtime: loanquality_test/loanquality_test_runtime.
- **63 application operations**, including eight Phase8 decision/policy operations and fourteen core review/request operations. See [API inventory](documentation/api/endpoints.md) and [migration history](documentation/database/migration-history.md).
- Runtime roles have SELECT/INSERT only on published policies, outcomes and provider attempts; assignments are SELECT only; executions permit required pending updates but not DELETE. Three database triggers protect published/completed evidence.
- Policy publication requires policy:manage, bound CSRF/Origin and an author-scoped key; only the next version is accepted. Immutable canonical definitions/checksums and implicit [start,next start) intervals preserve history. Approval-bearing policy publication requires compatible ordered credit/DTI rejection guards.
- Simulation requires policy:simulate and creates no live decision. Historical replay additionally requires exact evaluator assignment and uses stored policy/facts with explicit algorithm compatibility.
- Recovery requires an active assigned Risk Analyst with decision:evaluate, a current quoted revision and new key. The guarded owner assignment command verifies evaluator/state/lease and audits assignment without granting any role/permission. Administrator base role gains no direct underwriting/application access.

## Assessment behavior

The portal now calls **POST /api/v1/loans/{id}/submit-assessment**. It validates/freezes the draft, records its source submission, pins policy and commits a RUNNING fenced claim before mock providers. The earlier **/submit** remains record-only compatibility. Its existing keys and response snapshots do not trigger a new evaluation. Historical SUBMITTED records need explicit assigned recovery.

VALIDATING -> KYC_PENDING -> RISK_ASSESSMENT -> FRAUD_CHECK -> DECISION_PENDING checkpoints commit outside provider waits. One active execution and one automatic outcome are enforced. Attempts retain coded outcomes, HTTP status, duration and correlation. Finalization checks live authorization/assignment, loan state, claim/lease and KYC revision/expiry. Completed execution responses become immutable; an old key retains its original payload/ETag/status even after successful recovery.

Required dependency failure is a technical 503/PROCESSING_ERROR with no business decision. A crashed process leaves the last checkpoint/lease until explicit recovery; there is no automatic worker or 202 promise. Revocation during provider work cannot publish an outcome. A late expired-claim response cannot replace a recovered decision.

Initial policy order: availability; zero/missing data review; incomplete KYC review; significant/unknown fraud review; score <600 rejection; exact projected DTI >50% rejection; score >=750 and DTI <=35% approval; otherwise review. Exact rational comparisons preserve equality/rounding boundaries and ignore ambient Decimal context. Rule/guard truths and selected reason are retained.

Credit/income/fraud are controlled mock facts, with current defaults 760/60000.00/LOW. Declared credit/income never substitute for those facts. Existing debt is explicitly the frozen applicant declaration; payment uses frozen product/principal/tenure through DEMO-FIN-1. Public assessed values distinguish these sources and round only the DTI display. Internal fraud/provider details remain scoped to the assigned evaluator. No real verification or credit offer is claimed.

DEMO-FRAUD-1 uses maximum signal: LOW/0 without flags, MEDIUM/50 for shared synthetic contact/device or inconsistent facts, HIGH/80 for duplicate synthetic identity; unknown evidence remains UNKNOWN. All internal indicator codes are retained, and none establishes real fraud. Device flags are controlled mocks, not collected fingerprints. The current product floor is 600; another floor fails closed until explicit mapping is added.

The portal shows current outcomes, public reasons, policy/algorithm references, assessed values and application history, and filters all supported statuses. A confirmed technical 503 navigates to the recorded failure; it is not treated as an uncertain write. Truly unconfirmed requests keep the original in-memory key/revision for explicit retry. Fresh detail reads prevent cached capabilities. MANUAL_REVIEW can be withdrawn, preserving evidence; APPROVED/REJECTED remain terminal. Core assigned resolution is now exposed through the review APIs; core reviewer screens now expose that flow; administrative assignment UI is now verified; controlled evidence fulfillment remains pending.

## Final verification and evidence

**scripts/verify-phase8.ps1 exited 0 on 16 December 2026.**

| Suite/check | Observed result |
| --- | --- |
| Backend | **490 passed**: Phase 7's 388 plus 89 engine/risk/fraud/policy, ten API/persistence/replay and three committed concurrency cases. |
| Independent SQL | **26 passed** baseline schema/constraint regressions. |
| Independent HTTP | **50 passed**: prior 37 plus 13 independent decision/provider/publication/grant cases, with no backend imports. |
| Edge browser | **33 passed**: prior 30 plus three real approval/rejection/technical-failure journeys. |
| Build/static | TypeScript/Vite: 2,364 modules; backend Ruff lint/format: 75 files; strict MyPy: 68; scoped QA/runner Ruff lint/format: 20. Both pip checks, npm graph and both drift checks passed. |

**599 distinct passing cases; zero final failures/errors/skips.** A final small status-filter update passed a new build and six affected browser rechecks (27 deselected), excluded from the distinct total. Reports remain backend/reports/phase8-backend.* and qa/reports/phase8-database.*, phase8-auth-http.*, phase8-browser.*; focused and failed artifacts remain alongside them. [The verification record](documentation/testing/phase-8-verification.md) explains exact scope, failures and limits.

Initial integration fixed a provider subject-format mismatch and policy publication's inappropriate reuse of the loan-specific idempotency resource. Two full-gate HTTP runs reached shared loopback registration/verification limits after 31 passes. Guarded cleanup now resets only the seven exact IP buckets for the owned runner's ephemeral scope between independent cases. Production limits, identity buckets and every within-case attempt remain intact. The corrected 50-case HTTP and full gate passed.

Actual approved/KYC/calculator/public-page screenshots were captured; the approval screen was visually inspected. A bounded scan of **24 Phase 8 HTML/XML artifacts**, including failed reports, found no configured URLs/passwords/keys, known backend/QA fixture passwords or JWT-shaped strings. Private ignored local mail captures intentionally contain synthetic tokens. This is not a full secret/a11y/visual audit.

## Final state, traceability and limits

Guarded reads found zero account, applicant, loan, finance, history, idempotency, session/token/outbox, KYC/control, execution, decision, provider-attempt or assignment rows in both databases. Each preserves **five roles, 25 permissions, five products and one checksum-checked seed policy**. Eighteen runtime privilege assertions and three immutable triggers were checked per database. Unrelated anonymous audit/HMAC counters remain. No standing administrator exists.

RTM: **84 rows: 59 PARTIAL, 25 PLANNED**. FR-REV-002 now has local domain and transactional persistence evidence; Review event persistence/HTTP and core reviewer/applicant UI are verified; controlled evidence fulfillment and human acceptance remain pending. Independent QA (BIZ-003) and critical E2E (FR-QA-006) gain scoped Phase 10 evidence, alongside POM/testability/ownership/replay links. Controlled evidence fulfillment, detached-checkout/parallel acceptance and human execution remain pending. Phase 11 extends the scoped API/SQL/Newman evidence without changing these implementation totals. No whole requirement is accepted.

Full browser regression was verified on installed Edge on Windows; Chromium/Firefox/WebKit each passed the documented three-case compatibility sample. Full review event/workqueue UI, policy administration pages, real providers/identities, outcome notifications, payments, operational backup/restore/RPO/RTO, production security/load, coverage percentages, long-running stress, full accessibility, other browsers, cross-platform CI, deployment and graph/workflow/ML remain pending. Phase 9 records planned manual cases and actual agent exploration/defects; automated runs and agent screenshots are not completed human manual cases. The 84 broad requirement charters provide planning links, not complete focused acceptance coverage.

## Lifecycle and replay

Owned API/Vite processes are stopped; ports 8001/5173 were confirmed free. The project PostgreSQL cluster is **stopped** with data/catalog/keys preserved. No broad data cleanup or schema reset occurred.

From project-root PowerShell:

```powershell
& './scripts/setup-local.ps1' -PythonExe 'D:/Anaconda/python.exe'
& './scripts/verify-phase8.ps1'
```

For a fresh environment follow the Phase 8 guide's install/migrate/seed commands first. Start ordinary backend/frontend in separate terminals with their existing scripts. Use only synthetic accounts and generated evidence; deliberate staff configuration/recovery uses the guide's guarded command and existing authenticated API flow.
