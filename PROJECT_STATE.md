# Project state

Updated **23 December 2026 (Asia/Calcutta)**.

## Current phase

**Phase 12 preflight/design is prepared; Neo4j implementation is deferred by the core-first gate.** The original master prompt requires Levels1?2 completion before substantial optional infrastructure, and the delivery plan places graph work after core readiness. Source publication and CI were explicitly approved; the first hosted run failed at a fresh-environment packaging bootstrap gap. A corrected hashed development toolchain passed clean local installation and focused regression, but its push was blocked by automatic approval review pending approval for the additional CI-fix payload. Human/core acceptance remains pending. No exception is assumed and no graph execution/installation is claimed.

Prepared: [graph/outbox design](documentation/graph/phase-12-design.md),26 planned graph cases and a [core CI workflow](.github/workflows/core-qa.yml) with count/hash-only artifact export. The current manual pack has **130 NOT_RUN cases**; the104-case Phase11 baseline remains preserved. FR-ADV-001 stays PLANNED/NOT_RUN. See [entry gaps](documentation/testing/core-readiness-before-graph.md) and [actual preflight results](documentation/testing/phase-12-preflight-verification.md).

Actual local checks: **490 backend cases passed** with lint/types; **25 framework checks passed**, including seven new CI export checks and two CI masking checks; actionlint and seven workflow PowerShell blocks passed static checks. The Phase10 success path now clears the expected diagnostic exit1 only after strict validation. The exporter reads current backend and retained Phase10/11 reports; no fresh hosted/all-suite run is implied.

Next: obtain approval to publish the CI-only correction/follow-ups, then verify the hosted run, then close the remaining agreed core gates before substantial graph implementation. The approved source is published through6e59ba6. Hosted run51282564737 failed during development dependency installation; no application tests ran. Explicit hashed pip/setuptools pins fix the fresh bootstrap gap without changing prior application pins; see documentation/testing/core-ci-verification.md for the current hosted result. Manual review resolution, release/recovery acceptance, human execution and the legacy Newman five-high/five-moderate tooling findings remain open. Local application schemas/routes/pins are unchanged.

Read [the Phase 8 guide](documentation/decisions/phase-8-risk-and-decisions.md), [ADR 0005](documentation/architecture/adr-0005-versioned-synthetic-decisions.md) and [the verification record](documentation/testing/phase-8-verification.md) for exact contracts, commands, file purposes and limits. Earlier phase records remain preserved.

## Environment and source

- Workspace: D:/Automated Loan Decisioning QA Framework; Windows/PowerShell. Python 3.13.12 at D:/Anaconda/python.exe, Node 24.17.0/npm 11.13.0 and PostgreSQL 18.6. Separate backend/QA virtual environments retain hash locks.
- **No Phase 8 dependency was added or upgraded.** Both pip checks and the installed top-level npm graph passed. React/TypeScript/Vite, finance, HTTPX/Pillow and Playwright pins retain the Phase 7 baseline.
- Ignored .env/.local preserve database credentials and separate development/test signing/mail/document keys. QA runners use ephemeral signing/rate scopes without rotating persistent keys.
- GitHub origin is https://github.com/Mohan0223/LoanQuality-AI-Intelligent-Loan-Decisioning-QA-Automation-Framework-. The owner explicitly approved publication and CI; source is published. Run51282564737 failed during initial dependency setup; the corrected bootstrap lock is locally verified and awaits additional publication approval. No second CI run has occurred. No Site registration/publication, external email/provider call or deployment occurred. Synthetic data only.

## Database and authority

Both databases are at **0006_policy_publication_keys (head)** with clean drift checks: **28 application tables** plus Alembic's version table. Revision 0005 adds policies/executions/automatic decisions/assignments/provider attempts; 0006 adds policy publication keys after integration identified that the earlier idempotency resource FK is loan-specific. Earlier applied migrations were preserved; no reset/downgrade/rebuild was run.

- Cluster: 127.0.0.1:55432. Development owner/runtime: loanquality_migrator/loanquality_app; test owner/runtime: loanquality_test/loanquality_test_runtime.
- **49 application operations**, including eight new decision/policy operations. See [API inventory](documentation/api/endpoints.md) and [migration history](documentation/database/migration-history.md).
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

The portal shows current outcomes, public reasons, policy/algorithm references, assessed values and application history, and filters all supported statuses. A confirmed technical 503 navigates to the recorded failure; it is not treated as an uncertain write. Truly unconfirmed requests keep the original in-memory key/revision for explicit retry. Fresh detail reads prevent cached capabilities. MANUAL_REVIEW can be withdrawn, preserving evidence; APPROVED/REJECTED remain terminal. No assigned manual task/override is invented.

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

RTM: **84 rows: 57 PARTIAL, 27 PLANNED**. Independent QA (BIZ-003) and critical E2E (FR-QA-006) gain scoped Phase 10 evidence, alongside POM/testability/ownership/replay links. Manual review resolution, detached-checkout/parallel acceptance and human execution remain pending. Phase 11 extends the scoped API/SQL/Newman evidence without changing these implementation totals. No whole requirement is accepted.

Full browser regression was verified on installed Edge on Windows; Chromium/Firefox/WebKit each passed the documented three-case compatibility sample. Full manual review resolution/work queues, policy administration pages, real providers/identities, outcome notifications, payments, operational backup/restore/RPO/RTO, production security/load, coverage percentages, long-running stress, full accessibility, other browsers, cross-platform CI, deployment and graph/workflow/ML remain pending. Phase 9 records planned manual cases and actual agent exploration/defects; automated runs and agent screenshots are not completed human manual cases. The 84 broad requirement charters provide planning links, not complete focused acceptance coverage.

## Lifecycle and replay

Owned API/Vite processes are stopped; ports 8001/5173 were confirmed free. The project PostgreSQL cluster is **stopped** with data/catalog/keys preserved. No broad data cleanup or schema reset occurred.

From project-root PowerShell:

```powershell
& './scripts/setup-local.ps1' -PythonExe 'D:/Anaconda/python.exe'
& './scripts/verify-phase8.ps1'
```

For a fresh environment follow the Phase 8 guide's install/migrate/seed commands first. Start ordinary backend/frontend in separate terminals with their existing scripts. Use only synthetic accounts and generated evidence; deliberate staff configuration/recovery uses the guide's guarded command and existing authenticated API flow.
