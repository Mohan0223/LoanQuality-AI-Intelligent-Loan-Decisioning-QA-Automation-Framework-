# Phase 0: requirements baseline

> **Historical planning baseline, 29 November 2026.** The user instructed continuation into Phase 1, whose local foundation was verified on 30 November. Statements/checklists below describe the original planning stage. Consult [current project state](../../PROJECT_STATE.md) and [scoped execution evidence](../testing/phase-1-verification.md) for implemented versus pending work; current implementation/verification progress is tracked in the RTM, without treating partial evidence as full acceptance.

Project: **Automated Loan Decisioning QA Framework**. Suggested demonstration product name: **LoanQuality AI**.

Baseline date: **29 November 2026, Asia/Calcutta**. Status: **DRAFT FOR USER REVIEW**. Every requirement below is **PLANNED**; none is claimed implemented, tested, or accepted. This document translates the supplied master request into a reviewable release baseline. New requirements and changes retain their IDs and enter the change log.

## 1. Overview and problem statement

Build two systems: a synthetic loan decisioning application and an independently executable QA framework. The application gives the tests a realistic system under test; the QA framework is the central academic contribution. It must demonstrate how incorrect financial calculations, invalid state transitions, duplicate submissions, unauthorized access, inconsistent stored decisions, and provider failures are detected before release.

The application starts as a React frontend, FastAPI modular monolith, and PostgreSQL database. The independent test project exercises deployed interfaces through URLs and explicitly authorized test databases. Application unit tests may import pure domain code; independent acceptance tests must not require backend imports. Neo4j, editable workflows, and ML are later extensions behind defined interfaces.

This is an independent educational fintech demonstration using synthetic data. Decisions are demonstration outcomes, not lending advice or credit offers. It does not implement or represent Provenir's proprietary software, connect to real KYC/credit providers, or claim regulatory certification. The learner's Windows 11, VS Code, PowerShell, and 16 GB RAM are supplied context, not verified system inventory. Phase 1 will verify installed software and select compatible versions before installation.

## 2. Business requirements

| ID | Business outcome | Acceptance evidence when implemented |
| --- | --- | --- |
| BIZ-001 | Demonstrate an understandable loan journey from registration through an explained outcome. | Synthetic applicant completes a recorded end-to-end journey and sees only their own information. |
| BIZ-002 | Prevent incorrect financial decisions caused by arithmetic, boundary, or rule defects. | Independent expected-value examples, boundary cases, and decision-table tests match persisted results. |
| BIZ-003 | Make QA automation the principal reusable deliverable. | A clean QA checkout can run configured API/UI tests against a separately started application without backend imports. |
| BIZ-004 | Preserve decision accountability and reproducibility. | An evaluated application identifies immutable input, product, and policy versions and the reason-code trace. |
| BIZ-005 | Demonstrate least privilege and reliable integration failure handling. | Negative authorization and injected timeout/failure journeys pass without accidental approval or sensitive disclosure. |
| BIZ-006 | Support repeatable local and CI execution. | Documented Windows instructions and CI produce real reports and store artifacts tied to the build. |
| BIZ-007 | Support academic and interview explanation with honest evidence. | Documentation separates planned from verified work and uses actual results, screenshots, and references when available. |
| BIZ-008 | Deliver an achievable core before optional infrastructure. | Levels 1 and 2 meet their acceptance gate before substantial Neo4j, visual workflow, ML, or Kubernetes work. |

## 3. Release scope and MoSCoW priorities

**MVP means the first accepted release, not everything in the master request.** Complete Levels 1 and 2 first. Baseline KYC, deterministic fraud indicators, product/policy version preservation, and minimal manual review are included because the core decision paths depend on them. Advanced graph, workflow, and model capabilities remain separate milestones. This allocation is proposed for review; it does not silently remove advanced requirements.

| Priority | Release allocation | Included scope and boundary |
| --- | --- | --- |
| Must Have | Core, Levels 1 and 2 | React/TypeScript candidate frontend, FastAPI, PostgreSQL/Alembic, complete account lifecycle, five-role backend RBAC, product catalog/version snapshots, draft/submitted loans, financial engine, deterministic rules, simple applicant/admin dashboards, audit history. |
| Must Have | Core decision dependencies | Synthetic document upload/verification, deterministic mock providers and baseline fraud flags, explainable outcomes, assigned manual review/recommendation and explicitly authorized final resolution. No graph/model needed to finish a core journey. |
| Must Have | Independent QA | Manual cases and RTM, Python/Pytest, Playwright/POM, API/Postman/Newman, real PostgreSQL validation, financial unit tests, all six critical E2E journeys, reproducible reports, CI gates. The source's five-journey MVP count is a minimum; this baseline explicitly includes unauthorized access as the sixth. |
| Must Have | Reproducibility and demonstration | Environment separation, secrets outside source, migrations, controlled deployment instructions, health checks, basic backup/restore procedure and measured recovery demonstration before declaring deployed data recoverable. |
| Should Have | Advanced, after core gate | Neo4j fraud relationships and reconciliation, immutable visual workflow versions, richer review queues and simulations, compared Logistic Regression/Decision Tree/Random Forest/XGBoost models with evaluation/explainability, amortization/borrowing-cost calculations, in-app notifications, full QA results import dashboard, contract/performance/security/a11y/visual suites, three-browser and parallel regression. |
| Could Have | Optional, after measured need | SHAP detail beyond the required chosen-model explanation, MLflow/Evidently, mutation testing, Redis, background workers, Prometheus/Grafana/OpenTelemetry, expanded analytics, dark mode and additional UI polish. |
| Won't Have in current release | Explicit exclusions | Real lending, real customer KYC/financial documents, live bureau/payment access, proprietary vendor replication, production compliance claims, paid hosting provision without an approved destination, microservices/Kubernetes/blue-green/canary infrastructure. These can be reconsidered through scope change. |

The candidate stack follows the requested technologies; package necessity, current official compatibility, exact versions, lockfiles, and production/development separation will be recorded in Phase 1 before packages are installed. This baseline does not declare any package version installed or supported.

## 4. Functional requirements

Each row is one traceable capability with explicit observable acceptance criteria. All rows have status **PLANNED**. `Core` is a Must Have; `Advanced` is a Should Have unless a row explicitly says optional. Detailed business rules use `BR-*` IDs in [the domain design](02-domain-design.md). Detailed test design belongs to [the QA strategy](03-qa-strategy.md).

### 4.1 Authentication and authorization

| ID | Release | Requirement | Observable acceptance criteria |
| --- | --- | --- | --- |
| FR-AUTH-001 | Core | Register an applicant account. | Name, valid normalized unique email, matching 12–128 character password, and accepted demonstration terms are required; duplicate normalized email is rejected even under a race; the server assigns Applicant regardless of posted role fields. Passwords are not trimmed, normalized, or logged. The 128-character upper limit is a proposed configuration. |
| FR-AUTH-002 | Core | Verify email through the local simulated mail service. | A time-limited single-use token verifies the intended account; expired/reused tokens fail; unverified accounts cannot submit applications; no real delivery is required locally. |
| FR-AUTH-003 | Core | Authenticate with controlled attempts and expiring sessions. | Valid credentials create an access session; invalid/disabled credentials fail without a stack trace; configured rate limits return 429; expired/tampered tokens cannot access protected endpoints. |
| FR-AUTH-004 | Core | Refresh and revoke sessions securely. | Refresh tokens rotate and are stored as hashes server-side; replay of a consumed token revokes its session family; logout revokes the session; browser long-lived tokens use HttpOnly cookies, not persistent JavaScript storage; cookie writes receive CSRF/origin protection. |
| FR-AUTH-005 | Core | Recover forgotten passwords without unnecessary enumeration. | Known and unknown emails receive the same public response; valid reset tokens expire and are single-use; successful reset invalidates existing sessions and old credentials. |
| FR-AUTH-006 | Core | Change a password and update permitted profile fields. | Reauthentication is required for password change; name/contact updates cannot edit roles, verified credit assessments, ownership, or decisions; security-sensitive changes invalidate affected sessions. |
| FR-AUTH-007 | Core | Manage activation and role changes. | Authorized administration can disable accounts/change role assignments; disabled users and stale authorization cannot continue using old tokens; every change is audited; self-service registration cannot grant staff roles. |
| FR-AUTH-008 | Core | Distinguish concurrent sessions and token purpose. | Session families can be revoked independently; verification, reset, refresh, and access credentials cannot be used interchangeably; token values and passwords never appear in application logs or exported reports. |
| FR-RBAC-001 | Core | Enforce server-side permissions and resource scope. | Unauthenticated callers receive 401; authenticated disallowed operations receive 403 or a non-disclosing 404 for inaccessible resources; changing an object ID cannot expose another applicant's data. |
| FR-RBAC-002 | Core | Restrict staff access by assignment and purpose. | Officers see assigned applications/reviews; analysts see authorized risk work; administrators manage configuration without automatic underwriting authority; QA accounts see authorized synthetic test/report data only. |
| FR-RBAC-003 | Core | Apply the same permissions to APIs and navigation. | Hidden screens cannot be reached through direct endpoint calls; roles/grants are checked on each protected action; rejected access and grant changes are audited without sensitive payloads. |

### 4.2 Products and applications

| ID | Release | Requirement | Observable acceptance criteria |
| --- | --- | --- | --- |
| FR-PROD-001 | Core | Maintain a demonstration loan catalog. | Personal, education, business, vehicle, and home product categories are supported; each version defines amount/tenure/rate/credit-score/required-document limits, status, and effective date; only active eligible products can be submitted. |
| FR-PROD-002 | Core | Validate and version product configuration. | Authorized administrators create a new version rather than rewriting published history; negative rates, reversed bounds, and ambiguous overlapping effective configurations fail validation; deactivation does not rewrite prior decisions. |
| FR-PROD-003 | Core | Preserve evaluated product and policy versions. | Submission/evaluation stores the exact published versions and relevant input snapshot; future configuration changes do not change an existing application's EMI, decision explanation, or historical replay. |
| FR-LOAN-001 | Core | Offer the five-step loan application journey. | Applicant details, financial profile, loan requirements, synthetic KYC, and review/terms are editable in a draft; a summary shows estimated rate and EMI before submission. |
| FR-LOAN-002 | Core | Save, resume, and update owned drafts. | A user resumes their persisted draft after a new login; draft updates require a current revision; other users and stale writers cannot overwrite it. |
| FR-LOAN-003 | Core | Validate submitted values at API and form boundaries. | Configured age 18–75, credit score 300–900, amount INR 10,000–5,000,000 and tenure 6–360 months are checked along with narrower product limits; negative finances, future birth dates, bad types/precision, empty required strings, excess lengths and unsupported enums fail; zero income is valid input but evaluated separately for eligibility. |
| FR-LOAN-004 | Core | Submit atomically with an application reference and idempotency. | A valid draft moves once to SUBMITTED and receives a unique reference; identical retries under the same scoped idempotency key return the original result; changed payload/key reuse conflicts; concurrent submission commits one state change and one decisioning execution. |
| FR-LOAN-005 | Core | Apply the explicit state machine. | Only documented transitions succeed; terminal results cannot be rewritten through ordinary updates; provider failures are recorded as processing failures or pending review as specified, never as an automatic rejection caused solely by an outage. |
| FR-LOAN-006 | Core | View/search/filter owned history and explanations. | Paginated lists, details, chronological status history, permitted reason codes, and a downloadable synthetic summary agree with stored versions; scoped filters cannot widen authorization. |
| FR-LOAN-007 | Core | Withdraw an eligible application. | An owned DRAFT, SUBMITTED, or MANUAL_REVIEW application may be withdrawn only under the domain transition rules; terminal/in-flight forbidden transitions return conflict; history records actor, time, and reason. |

### 4.3 Financial calculations, KYC, and decisioning

| ID | Release | Requirement | Observable acceptance criteria |
| --- | --- | --- | --- |
| FR-FIN-001 | Core | Calculate EMI with decimal arithmetic. | Standard monthly reducing-balance EMI and the zero-rate `principal / months` case match independently specified expected values; invalid tenure/rate/precision fail clearly; currency is rounded only at documented boundaries. |
| FR-FIN-002 | Core | Calculate existing/projected DTI and repayment summaries. | Projected DTI includes existing monthly debt plus new EMI, divided by monthly income; zero income has an explicit non-approvable result without division errors; interest, total repayment, disposable income, and affordability are explainable. |
| FR-FIN-003 | Core | Keep calculations authoritative on the server. | Frontend estimates and server results use the published product inputs; clients cannot submit an altered EMI, rate, or risk score to override authoritative evaluation; financial boundary/rounding/property tests cover the engine. |
| FR-FIN-004 | Advanced | Provide amortization, remaining-principal, fee, and effective borrowing-cost calculations where applicable. | A documented decimal schedule reconciles opening/closing principal, interest and repayments, including final-installment rounding; remaining principal matches the schedule after a stated number of payments; configured synthetic fees and the selected effective-cost convention are disclosed and verified against independent examples. Unsupported fee/timing conventions are rejected rather than presented as a regulatory APR. |
| FR-KYC-001 | Core | Accept only controlled synthetic documents. | Demonstration identity/address/income categories require allowlisted MIME/signature/extension combinations and size limits, generated storage names, private storage, scoped download authorization, and no path traversal or executable serving. Limits are configured and documented before upload implementation. |
| FR-KYC-002 | Core | Track deterministic mock KYC verification. | Submitted documents have explicit pending/verified/failed/manual-review outcomes, timestamps and provider references; scenario choice is restricted to isolated test controls; applicants cannot set their own verification result. |
| FR-KYC-003 | Core | Simulate provider success and failure safely. | Seeded success, invalid data, delay, timeout, unavailable and malformed-response scenarios are reproducible; timeouts/retries are bounded; ambiguous side effects are not blindly retried; failures record correlation IDs and do not fabricate credit/KYC facts. |
| FR-KYC-004 | Core | Produce baseline fraud and risk assessments. | Deterministic credit/DTI categories and synthetic duplicate-identity/device/contact indicators produce versioned assessments and reason codes; indicators are evidence for demonstration review rules, not proof of real-world fraud. |
| FR-DEC-001 | Core | Execute the fixed core decision pipeline. | Validation, KYC, risk, fraud, and decision stages run in the documented order from persisted inputs; one final automatic outcome is committed per execution; intermediate state/history are visible to authorized users. |
| FR-DEC-002 | Core | Apply explicit policy precedence and boundaries. | All mandatory rejection/review/approval conditions and equality boundaries follow the approved BR table; missing/stale provider data cannot silently become a pass; the same frozen inputs/version give the same result. |
| FR-DEC-003 | Core | Version and validate decision policies/rules. | Only authorized administrators publish a validated new version; operators/fields/actions are allowlisted and never evaluated as arbitrary code; existing executions keep their pinned version. Rich visual editing is advanced. |
| FR-DEC-004 | Core | Explain and audit each outcome. | A stored decision contains outcome, reason codes, assessed values, matched rule identifiers, policy/product versions and evaluation time; applicant-facing output removes internal fraud details and staff notes. |
| FR-DEC-005 | Core / Advanced | Replay historical evaluations and simulate policy changes. | Core: deterministic replay with original frozen facts reproduces the original outcome without overwriting it. Advanced: analysts compare candidate policies on synthetic snapshots; simulation cannot commit a live decision. |

### 4.4 Review, audit, and user interface

| ID | Release | Requirement | Observable acceptance criteria |
| --- | --- | --- | --- |
| FR-REV-001 | Core | Manage an assigned manual review task. | Authorized staff can see assigned review facts, request additional synthetic evidence, add internal comments and recommend approve/reject; applicants and unassigned staff cannot read internal notes. |
| FR-REV-002 | Core | Resolve an authorized manual decision with concurrency checks. | An assigned staff reviewer must have the explicit `decision:override` grant; a reason, existing decision reference, reviewer, timestamp and pinned policy are mandatory; stale/duplicate concurrent resolutions conflict; prior decisions remain in history and an audit event is committed. Base Administrator role alone is insufficient. |
| FR-AUD-001 | Core | Maintain append-only application and security audit history. | Registration/session actions, grant/configuration changes, status transitions, decisions and manual resolutions identify actor, action, target, time, and correlation ID; ordinary application users cannot alter audit records. |
| FR-AUD-002 | Core | Provide scoped audit/integration visibility. | Authorized administrators can filter/paginate redacted audit and provider status records; secrets, raw credentials and synthetic document bodies are absent; an error response links to a correlation ID without exposing a stack trace. |
| FR-NOTIF-001 | Core | Record durable synthetic notification intents. | Verification, password-reset, submitted-application and decision-outcome notifications have durable intent/status records; retries are bounded and deduplicated by event/recipient/channel; notification delivery failure cannot undo or duplicate a committed submission/decision; local email is sent only through the configured simulated mail service, with token material protected and absent from logs. |
| FR-NOTIF-002 | Advanced | Provide an in-app notification center. | Users can paginate only their own notifications and mark them read; unread counts reconcile to stored read states; event redelivery does not create duplicate entries; internal review/fraud details are excluded from applicant notifications. |
| FR-UI-001 | Core | Provide responsive, accessible application pages and components. | Public/auth, applicant form/history/detail/calculator, staff review and admin configuration pages work at agreed desktop/mobile widths; labels, keyboard focus, validation, loading/empty/error states and confirmation dialogs are consistent. |
| FR-UI-002 | Core | Make UI behavior testable and resilient. | Accessible role/name locators are available; stable test IDs supplement ambiguous controls; duplicate submissions are disabled while pending; errors can be retried safely; an error boundary prevents a blank application screen. |
| FR-UI-003 | Advanced | Extend the UI without destabilizing core tests. | Dark mode, graph viewer, visual workflow editor, model monitoring, rich integration dashboards and full QA reporting pages follow documented component props/loading/error/a11y behavior; reduced motion and stable layouts support automation. |
| FR-DASH-001 | Core | Show applicant and administrative summaries from stored data. | Applicant counts reflect only owned applications; admin counts/trends use authorized aggregate queries; empty datasets show empty states; demonstrated values reconcile to database queries for the same filters. |
| FR-DASH-002 | Advanced | Import and display actual QA execution metrics. | Each run records build/environment/test inventory and passed/failed/skipped/blocked outcomes; pass rate, code coverage and requirement coverage use separately documented denominators; no mock dashboard value is presented as an execution result. |

### 4.5 Independent QA and engineering delivery

| ID | Release | Requirement | Observable acceptance criteria |
| --- | --- | --- | --- |
| FR-QA-001 | Core | Maintain manual tests, RTM and defects. | Test cases include preconditions, synthetic data, steps, expected/actual results and evidence; every Must Have requirement maps to planned tests; actual execution and defect IDs remain empty/NOT RUN until observed. |
| FR-QA-002 | Core | Run independent browser automation with POM. | A separate Python environment executes Playwright/Pytest against configured URLs; page objects encapsulate locators/actions; fixtures isolate sessions/data; screenshots/traces are captured for failures and sensitive artifacts are controlled. |
| FR-QA-003 | Core | Validate APIs and OpenAPI contracts. | Pytest HTTP tests and Postman/Newman exercise positive/negative/auth/pagination/schema/idempotency behavior; tokens come from the configured test environment, never collection source; request examples match the published contract. |
| FR-QA-004 | Core | Validate real PostgreSQL storage and migrations. | Isolated SQL tests check constraints, ownership, versions, committed decision/history consistency and rollback; migration up/controlled recovery are verified on PostgreSQL; SQLite-only tests cannot satisfy this criterion. |
| FR-QA-005 | Core | Verify business logic with focused unit/property tests. | Financial, policy precedence, boundary, state-transition, and failure behaviors are deterministic; expected results are specified independently; unit coverage is reported without treating raw counts as proof of correctness. |
| FR-QA-006 | Core | Automate critical end-to-end journeys. | All six journeys—approval, policy rejection, manual review, provider failure, duplicate submission and unauthorized-resource access—are required and reported separately. This exceeds the source's minimum five-journey MVP count target without dropping the authorization journey. |
| FR-QA-007 | Core | Produce trustworthy reports and CI quality gates. | CI builds the frontend, checks static analysis/migrations/tests and publishes real machine-readable plus readable reports; required failing/skipped suites cannot produce a false green gate; counts/coverage/build identity are traceable to artifacts. |
| FR-QA-008 | Advanced | Extend independent QA by release risk. | Add contract, performance, authorized security, a11y, visual, graph, workflow, ML, three-browser and parallel suites as their implementation dependencies pass; optional mutation tests assess business-rule test strength. |
| FR-OPS-001 | Core | Provide reproducible configuration and health endpoints. | Documented clean setup separates development/test/demo configuration, pins verified dependencies with locks, avoids committed secrets, and exposes distinct liveness/readiness/version checks without sensitive details. |
| FR-OPS-002 | Core | Demonstrate controlled deployment and recovery. | Documented container/local commands start the declared services, run migrations and smoke tests; a synthetic PostgreSQL backup is restored in isolation and recovery observations are recorded; no production availability claim follows from a laptop run. |
| FR-OPS-003 | Core | Maintain project state and evidence-backed documentation. | PROJECT_STATE.md records phases, actual versions, files, endpoints, migration state, test runs, limitations and next actions; README/API/ADRs/diagrams/academic/interview notes evolve with implementation; no invented results, certificates or employment claims. |

### 4.6 Advanced financial decisioning

| ID | Release | Requirement | Observable acceptance criteria |
| --- | --- | --- | --- |
| FR-ADV-001 | Advanced | Analyze synthetic relationships in Neo4j. | Stable relational identifiers, idempotent graph writes, uniqueness constraints, versioned evidence and stale/unavailable graph behavior are documented; Cypher tests cover nodes/edges and suspicious clusters. |
| FR-ADV-002 | Advanced | Author and publish visual decision workflows. | Validated typed nodes/edges support one start, reachable termination and bounded execution; malformed cycles, unreachable nodes and unsupported configuration are rejected; published versions are immutable and in-flight runs remain pinned. |
| FR-ADV-003 | Advanced | Execute and inspect workflow versions. | Runs and node attempts record start/end/status/errors/version; retry/resume rules prevent duplicate side effects; third-party failures follow the approved failure policy; replay uses recorded input snapshots. |
| FR-ADV-004 | Advanced | Train, compare, and register evaluated ML models. | A licensed/synthetic dataset is documented; train/validation/test separation prevents leakage; Logistic Regression provides the initial baseline and Decision Tree, Random Forest, and XGBoost are evaluated as extended-scope comparisons using justified metrics, fixed splits, and seeded reproducibility; model/version/features and chosen-model explanations are registered. Models are installed when this phase begins; no algorithm is assumed superior and no accuracy is claimed before measured evaluation. |
| FR-ADV-005 | Advanced | Explain predictions and handle model failure. | Authorized predictions include model version/probability and permitted explanatory features; unavailable/incompatible models follow an explicit policy fallback or review path; predictions cannot bypass mandatory KYC/fraud/policy controls. |
| FR-ADV-006 | Advanced / Optional | Add recovery/monitoring/scale features when justified. | Advanced graph/model/workflow restoration and telemetry are verified for implemented modules; Redis/workers/events/microservices are proposed only after measured bottlenecks and a recorded ADR; optional infrastructure has no implied completion status. |

## 5. Non-functional requirements

All values below are proposed acceptance objectives, **not measured results**. Numeric defaults must be fixed in reviewed configuration and test plans before execution. Failed objectives produce evidence and an explicit scope/target decision rather than invented success.

| ID | Quality attribute | Proposed measurable acceptance criterion | Verification |
| --- | --- | --- | --- |
| NFR-001 | Financial integrity | Decimal-based persisted currency; no silent truncation; one committed financial decision/state effect for concurrent duplicate operations. | Independent expected values, precision/rounding boundaries, rollback and concurrent-idempotency tests. |
| NFR-002 | Authentication security | 100% of designated critical auth/session/RBAC tests pass; zero plaintext passwords/refresh/reset tokens in persistence or captured logs. | Critical suite, storage/log inspection and token lifecycle tests. |
| NFR-003 | Authorization/privacy | Every protected object action checks role/grant and owner/assignment; QA has no unrestricted data/admin access; only synthetic test/customer data is accepted for the demo. | Parameterized five-role and two-applicant negative matrix; redaction review. |
| NFR-004 | Local CRUD performance | Under a documented 20-user MVP workload, ordinary local CRUD endpoint P95 <500 ms. | Locust/API measurements recording hardware, build, dataset, warm-up, duration and load shape; adjust only with an approved measured baseline. |
| NFR-005 | Decision performance/reliability | Local decision workflow with fast mock providers P95 <2 seconds; valid-request error rate <1%; zero duplicate committed financial operations. | Controlled workload and injected concurrency; distinguish planned business rejection from HTTP/server failure. |
| NFR-006 | Resilience | No provider timeout/unavailable/malformed response automatically passes a mandatory check; retries have configured finite attempts/timeouts; every interrupted run remains recoverable or visibly failed. | Deterministic fault scenarios, timeline/audit assertions, controlled recovery tests. |
| NFR-007 | Maintainability | Frontend build, configured Python/TypeScript static checks and formatting pass; overall backend coverage target >=80%; decision-engine branch coverage target >=90%. | CI artifacts; percentages measure the named code scope and do not replace behavior tests. |
| NFR-008 | Testability | QA remote API/UI suites run from their own dependency environment without importing backend source; seeded fixtures and run-specific IDs isolate parallel runs; every required skipped suite is reported. | Clean-checkout run, repeat seeded execution, cross-run contamination checks. |
| NFR-009 | Accessibility/usability | Core journeys are keyboard operable with visible focus, input labels and understandable field errors; responsive layouts are reviewed at 360 px and 1280 px widths; contrast is measured for the chosen palette. | Manual keyboard/responsive review; automated accessibility checks added in advanced QA. Full standards conformance is not assumed from an automated scan. |
| NFR-010 | Pagination/resource use | Every unbounded collection uses server pagination with a documented finite maximum; pool sizes/timeouts/concurrency are configurable and their 16 GB laptop baseline is measured. | API boundary tests, query review and resource observation; no production scale claim. |
| NFR-011 | Auditability/observability | Each API request and decision run has a correlation identifier; critical writes commit audit/history consistently; passwords/tokens/document contents are excluded from logs. | Cross-layer trace checks, rollback tests, redaction inspection and unauthorized audit mutation tests. |
| NFR-012 | Reproducibility | A documented fresh setup creates schema from migrations and executes smoke tests using locked dependencies; all reports identify build and environment. | Clean local/CI execution; version inventory and migration history. |
| NFR-013 | Recovery/retention | A documented synthetic PostgreSQL restore is demonstrated; proposed local demo RPO <=24 hours with daily backups and RTO <=2 hours are measured before acceptance; artifact/document/log retention and cleanup are configured explicitly. | Isolated restore with row/version integrity checks and recorded timing; retention dry-run. These recovery values are project proposals, not service guarantees. |
| NFR-014 | Release quality | All critical smoke/auth tests and mandatory decision rules pass; migrations/build succeed; zero unresolved critical core defects or unaccepted critical dependency vulnerabilities; no unexplained flaky critical tests. | CI gate plus release evidence review; any exception must be recorded and approved before progression. |

## 6. Five-role permission matrix

Default deny applies to actions not explicitly allowed. Permissions are enforced in the backend even when navigation is hidden. A role does not override ownership or assignment. `Own` means the authenticated applicant's records; `Assigned` means an explicit current staff assignment; `Aggregate` excludes individual confidential details; `Test` means authorized isolated synthetic QA scope.

| Action | Applicant | Loan Officer | Risk Analyst | Administrator | QA Engineer |
| --- | --- | --- | --- | --- | --- |
| Register/self-profile/password/logout | Own | Own profile | Own profile | Own profile | Own profile |
| Read active product catalog | Yes | Yes | Yes | Yes | Test |
| Draft/submit/withdraw loans | Own, eligible states | No | No | No | No; use separate fixture Applicant credentials in test environment |
| View loan details/timeline/permitted explanation | Own | Assigned | Assigned risk cases | Aggregate by default | Test fixtures only, no general applicant directory |
| Upload/download synthetic KYC | Own | Assigned read/request evidence | Assigned verification facts | No raw document access by default | Test fixtures only |
| Read credit/fraud assessments | Permitted own explanation only | Assigned summary | Assigned risk details | Aggregate | Test/redacted facts only |
| Read graph relationships | No | No by default | Assigned, advanced | No by default | Authorized synthetic graph fixtures, advanced |
| Add internal review comments/request evidence | No | Assigned | Assigned | No by default | No |
| Recommend approval/rejection | No | Assigned | Assigned | No by default | No |
| Commit manual resolution/override | No | Assigned plus explicit grant | Assigned plus explicit grant | No base-role permission | No |
| Run non-committing decision simulations | No | No by default | Authorized synthetic scenarios, advanced | Configuration preview only if granted | Approved test scenarios only |
| Manage users/role assignments | No | No | No | Yes, audited | No |
| Manage product/policy/workflow versions | No | No | Recommend changes only | Yes, audited; workflow advanced | No |
| View system analytics | Own counts | Assigned work | Authorized risk aggregate | Aggregate | Authorized test/build aggregate |
| Read audit/integration status | Own public timeline only | Assigned review events | Assigned risk events | Redacted administrative audit | Test-run evidence/redacted test logs only |
| Read QA reports/defects/build version | No | No by default | No by default | Authorized summary | Authorized test reports/defects/build metadata |
| Modify risk score/decisions through profile/application payload | No | No | No | No | No |
| Edit/delete audit records | No | No | No | No through application APIs | No |

**Manual resolution proposal for review:** the five base roles do not automatically grant final underwriting authority. In the isolated demo, an administrator may assign the explicit `decision:override` permission through an audited, narrowly scoped reviewer capability to an assigned Officer or Analyst. The implementation must provision this capability deliberately so a MANUAL_REVIEW journey can reach a terminal state. The domain design defines the stored grant and authorization check. This is an educational control, not a real banking approval mandate. A person who can configure the system is not assumed authorized to approve loans.

The Applicant's financial form may contain a declared synthetic credit score for educational input validation. It cannot modify the authoritative mock-provider credit assessment, provider scenario, risk calculation, or decision. Test-only scenario controls must not be available through normal applicant endpoints or enabled in deployed demonstration mode.

## 7. User stories and acceptance examples

| Story | As a / I want / so that | Linked requirements | Acceptance example |
| --- | --- | --- | --- |
| US-001 | As an applicant, I want to save a draft so that I can finish after signing in again. | FR-LOAN-001, FR-LOAN-002 | Save step 2, close the session, sign in again, and resume the same owned draft without losing financial fields. |
| US-002 | As an applicant, I want a reasoned decision so that I understand the demonstration outcome. | FR-DEC-001, FR-DEC-004 | An approved/rejected/review application shows permitted reason codes and immutable evaluated version references, without internal staff notes. |
| US-003 | As an officer, I want an assigned review queue so that I act only on permitted work. | FR-RBAC-002, FR-REV-001 | An assigned task opens; a second officer's unassigned direct URL is rejected; recommendation changes no final outcome without override permission. |
| US-004 | As an administrator, I want versioned configuration so that policy edits do not rewrite past decisions. | FR-PROD-003, FR-DEC-003 | Publish a new rate/policy, replay the old application's frozen facts, and observe its original values/trace. |
| US-005 | As a QA engineer, I want to run tests against a configured deployment so that I can validate a build independently. | FR-QA-002, FR-QA-003, FR-QA-007 | A separate QA checkout and environment run selected smoke cases through configured URLs and produce report artifacts identifying the target build. |
| US-006 | As a risk analyst, I want reproducible simulations so that I can compare candidate rules without changing applications. | FR-DEC-005, FR-ADV-002 | An advanced simulation stores its own candidate version/result and leaves the original decision and state untouched. |

## 8. Acceptance boundaries and review checklist

Phase 0 acceptance requires review of the requirements, five-role matrix, scope allocation, domain rules, architecture, test strategy, risk register, plan, and RTM. Checking that files exist does not replace user review and does not mean the application is working.

- [ ] The business problem and independent educational scope are accepted.
- [ ] The Core/Advanced allocation is accepted, including the small KYC/fraud/review dependencies brought into core.
- [ ] The roles, assignment boundaries, explicit manual-resolution capability, and synthetic credit-source distinction are accepted.
- [ ] The domain design resolves financial rounding, zero income, boundary equality, precedence, invalid input versus business rejection, and outage behavior.
- [ ] The proposed performance, coverage, recovery and count objectives are understood as future targets.
- [ ] Every Must Have capability has a planned test link in the RTM; actual-result fields remain NOT RUN.
- [ ] Risks, dependencies, phase gates and the estimated 30-day plan are accepted or changes recorded.
- [ ] The user has reviewed Phase 0 before Phase 1 installation or application scaffolding begins.

MVP acceptance requires the master Definition of Done: running frontend/backend; full critical authentication/authorization; PostgreSQL and migrations; persisted submissions; correct financial/policy/state behavior; documented manual cases; independently running UI/API/SQL/E2E suites; actual reports; CI gates; no unresolved critical defects in declared scope; reproducible instructions; and explicit limitations. Advanced acceptance is separate and requires evidence for its implemented graph, workflow, ML, security, performance and monitoring modules.

## 9. Interview preparation tied to this baseline

| Level | Question | Answer |
| --- | --- | --- |
| Beginner | What is a requirement acceptance criterion? | An observable condition that decides whether a capability satisfies its requirement; for example, a duplicate scoped submission commits one outcome. |
| Beginner | Why do severity and priority differ? | Severity describes impact, such as another applicant's data being disclosed; priority describes how urgently the team fixes it. They are recorded separately. |
| Intermediate | Why separate the QA project from backend unit tests? | Unit tests can verify pure domain code quickly. Independent QA validates the deployed interfaces and does not accidentally depend on implementation internals. Both are needed. |
| Intermediate | Why is hiding an admin button insufficient? | A caller can invoke the endpoint directly. The server must authenticate, authorize the action, and check the target object's ownership or assignment. |
| Advanced | Why pin policy versions on an application? | A later configuration change must not rewrite the evidence behind an earlier outcome. Pinned versions and input snapshots make audits and historical replay meaningful. |
| Advanced | Why must a provider timeout differ from a rejection? | A timeout means required evidence is unavailable. Treating it as applicant ineligibility invents a business fact; the system needs an explicit pending/review/error path and bounded recovery. |

