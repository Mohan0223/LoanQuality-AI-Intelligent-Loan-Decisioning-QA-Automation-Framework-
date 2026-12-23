# Phase 0 independent QA strategy

> **Historical planning baseline, 29 November 2026.** The user instructed continuation into Phase 1, whose local foundation was verified on 30 November. Statements/checklists below describe the original planning stage. Consult [current project state](../../PROJECT_STATE.md) and [scoped execution evidence](../testing/phase-1-verification.md) for implemented versus pending work; current implementation/verification progress is tracked in the RTM, without treating partial evidence as full acceptance.

Status: **PLANNED / NOT_RUN**. Prepared 2026-11-29 (Asia/Calcutta). This is test design, not a claim that application tests or reports exist.

## Objectives, scope and responsibilities

Prove that the declared core application handles financial arithmetic, policy boundaries, authorization, state changes, duplicate effects and provider failures correctly. Demonstrate a reusable framework that can test an independently started build through configured URLs. Cover the Core requirements in [the baseline](01-requirements.md); add advanced suites only when their implementation dependencies pass.

The project owner reviews release scope and exceptions. The developer supplies the documented contract, deterministic mocks, isolated environment, migrations and build identifier. QA designs cases, runs authorized checks, preserves failures/evidence, tracks defects and recommends acceptance from actual results. These are project responsibilities, not appointed employees.

Out of scope: live banking/credit/KYC systems, real personal documents, production penetration/load testing, and assertions about regulated lending readiness. Neo4j/workflow/ML suites are deferred until those features exist. A planned test ID is neither an implemented test nor a passed result.

## Independent framework architecture

| Layer | Planned location / responsibility |
| --- | --- |
| Test | `qa/tests/`: scenarios and business assertions; Arrange/Act/Assert; no test-order dependence. |
| Page Object | `qa/pages/`: page reference, navigation, stable locators and user actions. Keep most business assertions in tests. |
| API client | `qa/clients/api_client.py`: configured HTTPX session, cookies/CSRF, expected status handling and sanitized request references. |
| Database client | `qa/clients/postgres_client.py`: parameterized read assertions against an explicit test database; no production repository imports. Neo4j client is advanced. |
| Data factory | `qa/factories/` and `qa/test_data/`: fixed oracle data plus seeded Faker/Hypothesis exploration. |
| Configuration | `qa/config/`: environment/base URLs/timeouts, test database identity, browser and secret inputs. Fail if mandatory values are missing. |
| Utility | `qa/utilities/`: unique run IDs, evidence naming, safe cleanup and timestamps. |
| Assertion | `qa/assertions/`: schema, money, persisted-state and scoped-access assertions that do not reuse the production decision implementation. |
| Reporting | `qa/reports/`, screenshots/traces/videos: JUnit, HTML and Allure result data with build/run/requirement IDs. |
| Execution | Independent QA environment/lock, Pytest config, PowerShell commands and later CI runner. |

Application source-level unit tests live separately in `backend/tests/`; React component tests live in the frontend. Those can import their implementation. Independent UI/API acceptance tests cannot import `backend.app`, its models or its business logic to compute expected results. SQL checks use a configured test schema contract, acknowledging that persistence checks are more coupled than HTTP checks.

```mermaid
flowchart TD
    Select[Select authorized environment and suites] --> Guard[Validate URLs database identity and configuration]
    Guard --> Ready[Wait for liveness readiness and build version]
    Ready --> Seed[Create run scoped synthetic fixtures]
    Seed --> Tests[Pytest scenarios and parameterized cases]
    Tests --> UI[Playwright POM browser actions]
    Tests --> API[HTTP API and OpenAPI checks]
    Tests --> SQL[Isolated PostgreSQL assertions]
    UI --> Result[Assertions and classified outcomes]
    API --> Result
    SQL --> Result
    Result --> Evidence[JUnit HTML Allure logs traces screenshots]
    Evidence --> Gate[Evaluate required suites and quality gates]
    Gate --> Cleanup[Clean only current run test data]
    Cleanup --> Publish[Retain sanitized artifacts and update RTM]
```

Cleanup and evidence collection run on failure as well as success. A cleanup error is reported and does not erase the original failure. The runner must still emit infrastructure failure evidence when environment setup cannot complete.

## Entry and exit criteria

Entry for a module: its requirement/acceptance criteria are reviewed; endpoints and roles are specified; compatible locked dependencies are installed; the target build is ready; migrations and synthetic fixture controls work; test identity is verified; provider scenarios are deterministic; no blocking prerequisite error remains.

Exit for a module: planned critical cases ran and passed; failures/retests retain evidence; relevant SQL/audit effects agree; no unresolved critical defect remains in declared scope; RTM and state reflect actual results. Required tests that are skipped or cannot start leave the gate blocked. A waiver identifies the specific requirement, risk, evidence, owner and expiry; it is never implied by an empty report.

## Test stages and coverage matrix

| Category | Core scope | Technique / expected evidence | Advanced expansion |
| --- | --- | --- | --- |
| Manual | Account, draft, submit, status/reasons, staff review, negative permissions | Equivalence classes, boundaries, decision tables, exploratory sessions; actual result/evidence per case. | Full graph/workflow/model/admin journeys. |
| Unit | Decimal EMI/DTI, policy priority, state rules, allowlisted configuration | Independent oracles; exact thresholds; property invariants; branch report. | Workflow validation, graph rules, model transforms and optional mutation. |
| API | Auth lifecycle, products, loans, KYC, decisions, reviews, health | HTTPX/Pytest and Postman/Newman; status/envelope/schema/headers/side effects. | Schemathesis and provider/consumer compatibility checks. |
| Database | Real PostgreSQL migrations, constraints, transactions and snapshots | Parameterized SQL, rollback, optimistic locking, committed API-to-SQL agreement. | Query plans, graph reconciliation and recovery. |
| UI | Applicant/admin/assigned staff critical pages | Playwright/POM, semantic locators, form/loading/errors, failure evidence. | Firefox/WebKit, parallel matrix, visual regression. |
| Integration | Provider success, timeout, malformed data, retry eligibility | Deterministic adapter scenarios and correlation/timeline assertions. | Circuit breaker, outbox restart and partial failure recovery. |
| E2E | Six journeys below across real UI/API/database | Versioned build/environment evidence and persisted-state checks. | Graph/versioned workflow/ML failure journeys. |
| Security | Critical session, CSRF, ownership, field allowlists, uploads, secrets | Role/object negative tests, code/dependency/secret scan findings. | Authorized OWASP ZAP, broader threat-based suite and container scans. |
| Accessibility | Labels, focus, keyboard, errors, responsive core flow | Manual keyboard and measured contrast review. | Automated checks plus manual WCAG 2.2 AA assessment of selected journeys; no blanket compliance claim. |
| Performance | Small documented 20-user baseline plus concurrency/idempotency correctness | Locust/API baseline with measured P95/error rate; concurrent submit/review assertions with zero duplicate effects. | Broader load/stress/spike/endurance and graph/workflow throughput. |
| Visual | Stable layouts and usable responsive states | Manual design review. | Deliberately reviewed screenshots with pinned browser/fonts/viewport/time/data. |
| ML | No model in core | Not applicable until implemented. | Schema/leakage/reproducibility/calibration/fairness/drift/explanation and unavailable-model tests. |

API coverage includes positive/negative input, authentication, authorization, status/envelope and schema compatibility, strict writable fields, precision, pagination defaults 20/max 100, stable sorting, filtering, idempotency key reuse, concurrency, safe errors, rate limits and provider contracts. Static `/loans/calculate-emi` routing must not be shadowed by `/{id}`.

SQL coverage includes PK/FK/UNIQUE/NOT NULL/CHECK constraints, numeric scale/ranges, normalized email races, immutable product/policy references, audit/history consistency, transaction rollback, refresh/reset digest storage, optimistic locking and migration correctness. SQLite unit-test results do not satisfy this stage; PostgreSQL behavior must be exercised on PostgreSQL.

## Six mandatory core E2E journeys

| Journey ID | Journey | Key assertions |
| --- | --- | --- |
| E2E-001 | Register → local email verify → login → draft → synthetic KYC → submit → automatic evaluation → approval/explanation | Exactly one committed decision, LOW verified risk, correct versioned amounts, owned public explanation and audit/history. |
| E2E-002 | Verified high credit risk → rule rejection → persisted explanation | A score below 600 rejects only after required evidence checks; correct deciding rule, no outage misclassified as rejection. |
| E2E-003 | Uncertain/medium case → assigned review → authorized resolution | Recommendations do not finalize; assignment plus explicit override grant and reason required; prior decision retained. |
| E2E-004 | Provider timeout → bounded retries → visible processing failure/review → recovery | No silent approval/rejection; safe resume from checkpoint and no duplicate effects. |
| E2E-005 | Concurrent/repeated submission with the same idempotency key | One committed submission; identical request returns original result/status; different payload conflicts. |
| E2E-006 | Applicant A attempts Applicant B's direct API/document/history URLs | Denial without protected fields; no write side effects; backend permissions independent of hidden navigation. |

The source minimum of five E2E journeys is a floor; all six named core risks are required. Graph synchronization, immutable visual workflow publication, database outage and advisory model failure become additional complete journeys as their phases are implemented. Database outage correctness is still covered in core integration tests.

## Initial manual cases and synthetic oracle data

The detailed cases below are **designed, unexecuted cases**. Shared execution fields for every case: Actual result = blank; Status = NOT_RUN; Environment/Browser/Application version/Execution date/Defect reference = not yet assigned; Automation status = PLANNED; Automated reference = planned ID shown below; Comments = Phase 0 design. Priority is a planning choice; a severity is assigned only if an actual defect is observed.

Shared preconditions: isolated test environment; unique run namespace; known published fixture product allowing INR 120,000 over 12 months at 0% annual interest; fixed policy; synthetic approved identity/address/income files; verified mock income/credit inputs. These fixtures are planned and do not exist yet. Only authorized test setup controls choose mock-provider scenarios; applicants cannot set verified results. Example email uses `example.test`. No real names, phone contacts or government identifiers are used.

**Independent arithmetic oracle:** 120000 / 12 = INR 10000 monthly EMI at zero interest. With monthly income INR 100000 and debt INR 10000, projected DTI = 20%. This uses a simple independent expected result; it is not an execution result. Add independently prepared non-zero interest examples before accepting the financial module.

| Case / automated reference | Requirement(s) / module / priority | Scenario, preconditions and steps | Expected result |
| --- | --- | --- | --- |
| TC-AUTH-001 / AT-AUTH-001 | FR-AUTH-001, FR-AUTH-002; Auth; P1 | Unique `learner.<run>@example.test`, matching 12+ character synthetic password held in test configuration, privacy consent. Register, retrieve verification through the authorized local mail fixture, consume the link/token, attempt to reuse it, then log in. | Applicant role assigned server-side; one normalized account; first verification succeeds, reuse fails safely; permitted login succeeds without exposing raw credentials in artifacts. |
| TC-DEC-001 / AT-DEC-001 | FR-FIN-001, FR-FIN-002, FR-DEC-002; Decision; P1 | Shared fixture, verified credit score 800, KYC VERIFIED and fraud LOW. Create/review draft, submit once and let synchronous evaluation finish; inspect the public explanation and database/history. | EMI 10000, projected DTI 20%; APPROVED with APPROVED_LOW_RISK, pinned product/policy/snapshot, one automatic decision; no internal fraud detail exposed to applicant. |
| TC-DEC-002 / AT-DEC-002 | FR-KYC-004, FR-DEC-002; Decision; P1 | Same valid fixture but verified score 599; all mandatory providers available and KYC verified. Submit/evaluate and inspect reason/trace. Repeat separately with score 600 and unchanged low DTI. | Score599 is REJECTED with CREDIT_SCORE_BELOW_LIMIT; score 600 does not match that rejection rule and enters MANUAL_REVIEW. Neither case auto-approves based only on low DTI. |
| TC-REV-001 / AT-REV-001 | FR-REV-001, FR-REV-002, FR-RBAC-002; Review; P1 | Valid fixture with score 700 enters review. Assigned Officer recommends approval. Attempt finalize without grant; then provision audited `decision:override` capability to that assigned synthetic reviewer, supply reason/reference/current version, and finalize twice. | Recommendation alone leaves review pending; first finalize without grant denied; explicitly authorized finalization appends one new decision and audit; duplicate/stale completion conflicts without rewriting the original MANUAL_REVIEW record. |
| TC-INT-001 / AT-INT-001 | FR-KYC-003, FR-DEC-001, NFR-006; Integration; P1 | Configure a mandatory mock credit provider to time out. Submit/evaluate; observe bounded attempts, processing state and safe error. Restore the deterministic provider and run an authorized retry. | No APPROVED/REJECTED outcome is created solely from timeout; persisted checkpoint/error and correlation ID are visible to permitted staff; retry resumes safely with one committed execution result. |
| TC-LOAN-001 / AT-LOAN-001 | FR-LOAN-004, NFR-001; Loan; P1 | Create one valid owned draft. Send the same submission command/idempotency key twice, including concurrent calls; inspect stored status/history. Reuse that key with a changed body. | Same request returns original response or recorded in-progress status without another submission; unique committed submission/audit effect; changed payload returns 409; no duplicate decision pipeline execution. |
| TC-RBAC-001 / AT-RBAC-001 | FR-RBAC-001, FR-RBAC-003; Authorization; P0 | Create distinct synthetic applicants A/B and B's application/private KYC document. Authenticate as A, request B's details/history/decision/document and attempt updates. Invoke direct admin endpoints as A and as QA. | Owner-scoped resources return non-disclosing404 or documented403 without B's fields; admin actions deny unauthorized roles; database unchanged; redacted access/security evidence records the denial. |

Full manual case records will expand each row into Test Case ID, Requirement ID, Module, Scenario, Title, Description, Preconditions, Data, Steps, Expected, Actual, Status, observed Severity, Priority, Environment, Browser, Application Version, Automation Status/Reference, Execution Date, Defect and Comments. The initial RTM gives every requirement a planned scenario; case steps are expanded in each module and Phase 9. Editable CSV is the initial exchange format; Excel test-case/defect workbooks are a later documentation deliverable.

## Boundary, decision-table and property design

- Credit score input validation: 299/300/599/600/749/750/900/901; distinguish schema rejection from a legitimate policy outcome.
- Projected DTI: just below/equal/above35% and50%; compare unrounded authoritative ratio under the documented precision policy. For example, income 100000, EMI 10000 and debt 25000 gives exactly35%; varying debt by one paisa crosses it without rounding to a whole percentage first.
- Age18/75, amount/tenure product edges, zero income, negative debt, future date, excessive precision, nulls and unsupported enums receive explicit expected behavior.
- Policy decision tables combine KYC incomplete, provider unavailable, significant fraud, score<600, DTI>50 and the approval conjunction; verify priority wins over later rules.
- State-transition tests cover every allowed edge plus representative forbidden terminal/in-flight actions and stale revision conflicts. Withdraw-versus-evaluate and concurrent-review races cannot both succeed incompatibly.
- Properties: total schedule components reconcile; zero interest totals equal principal within the explicit installment policy; repeated frozen input/policy yields the same outcome; simulation does not modify actual decisions; backend-authoritative values cannot be overridden by request fields.

Use pairwise combinations for secondary form options, seeded exploratory/error guessing for unexpected sequences and risk-based priority for financial/security defects. Properties supplement independent expected-value examples; they do not replace them or mirror production code.

## Fixture and cleanup isolation

Use session-scoped immutable configuration and reusable factories, function-scoped browser contexts and HTTP cookie sessions, and run/worker-specific data namespaces. Never share mutable logged-in storage between applicants or parallel workers. Synthetic emails, references, document paths and devices include the run/worker ID. Randomized exploration records its seed.

Create most data through public APIs. Privileged seed/provider controls are confined to isolated test environments, authenticated separately and disabled in deployed demonstration mode. QA base-role permissions do not grant administrative rights: fixtures use separately authorized Applicant/Officer/Analyst/Admin accounts when a scenario needs those personas.

Validate APP_ENV=test, an explicit database identity marker/allowlist, target host and current run ownership before cleanup. Parameterize SQL and restrict delete privileges to test fixtures. UI/API tests create committed records, so rollback of a test-client connection alone will not clean them. Delete only owned run data in FK-safe order, or use a disposable dedicated test database. A cleanup failure leaves identified fixtures and evidence; never reset a shared or demonstration database to make a test pass.

## POM, configuration and execution contract

Core page objects: BasePage, RegisterPage, LoginPage, ForgotPasswordPage, ApplicantDashboardPage, LoanProductPage, LoanApplicationPage, KYCPage, ApplicationHistoryPage, ApplicationDetailsPage, DecisionPage, AdminDashboardPage, UserManagementPage and ManualReviewPage. Add risk/fraud/workflow/QA report page objects with their advanced screens. Methods document inputs and perform reusable actions such as `navigate`, `create_application`, `upload_document` and `get_application_status`.

Prefer `get_by_role` and connected labels, then visible text or placeholders when stable, then intentional test IDs; use CSS only for a clear structural need and XPath as a last resort. Use Playwright auto-waiting, assertions and readiness polling with time limits. No unconditional sleeps or retries that hide defects.

Register strict markers: smoke, sanity, regression, ui, api, unit, integration, database, graph, e2e, security, performance, ml, contract, accessibility, visual, slow and critical. Unknown markers fail configuration. Core browser coverage begins with Chromium; advanced acceptance includes Chromium/Firefox/WebKit, both headed/headless options and isolated parallel execution.

Phase 10/11 will provide tested PowerShell commands for one test/module, markers/keywords, failed reruns, headed mode, workers, browser matrix and report formats, using the selected locked plugins. Those commands are not presented as runnable now because no QA dependencies or tests exist. The only current executable check is `scripts/verify-phase0.ps1`.

## Postman and contract plan

Use collection folders matching the API modules: auth, users, products, loans, KYC, risk, fraud, policies, decisions, workflows, reviews, ML, dashboard, audit, notifications and system. Export only non-secret environment templates (base URL, synthetic resource references, request/run ID). Preserve the chosen cookie/CSRF strategy rather than exporting long-lived credentials as collection variables.

Pre-request/test scripts create deterministic synthetic values, chain resource IDs, check status/envelope/schema and manage the cookie jar/CSRF header. Newman runs with explicit environment input and a verified reporter set; a failed assertion causes a non-zero CI result. Never export real tokens or silently raise latency thresholds to green a run.

Start contract checks with generated OpenAPI and mock provider schemas; cover required/optional fields, types, enums, error contracts and backwards compatibility. Unknown fields must follow the documented contract, not an arbitrary universal strictness rule. Consider Schemathesis or Pact only when their use improves the actual service boundaries.

## Reporting, metrics and failure classification

Each artifact identifies run ID, app version/commit, environment, suite/test/requirement ID, browser, timestamp/duration, status and sanitized failure/evidence references. Capture failure screenshots, traces and videos with controlled retention; use JUnit for CI, pytest-html for a readable report and Allure results/report when its CLI prerequisites are verified. Upload artifacts in failure-safe CI steps.

| Report status | Meaning |
| --- | --- |
| PASSED | Test completed and assertions passed in the identified run. |
| FAILED | Test body executed and an assertion/behavior expectation failed. |
| ERROR | Fixture, environment or unexpected execution error prevented normal evaluation. |
| SKIPPED | Explicit non-execution with a reason; never counted as passed. |
| BLOCKED | Reporting classification for an identified missing prerequisite; preserve Pytest's original underlying result/skip as well. |

Expected failures and unexpected passes must be reported explicitly; neither can silently satisfy a required critical check. Retries retain the first failed result and attempt count. A flaky critical test blocks clean acceptance until explained/remediated.

Pass rate = PASSED / (PASSED + FAILED + ERROR), within the named run/suite filter; show SKIPPED/BLOCKED separately. Requirement verification coverage = requirements with all required current acceptance checks passing / in-scope requirements; a planned mapping does not enter the numerator. Code line/branch coverage comes from the measured named code scope. Endpoint coverage counts the declared method/path pairs actually exercised and lists authorization/negative coverage separately. Browser coverage names browsers/versions actually run. Categories overlap: never sum unit/API/UI/decision labels as unique test totals.

## Proposed quality gates and targets

These are future objectives; current executed application tests = none.

- All critical smoke, authentication and authorization checks pass; required skipped/blocked/error suites fail the gate.
- Every mandatory decision rule and its priority/equality cases has tests; no unresolved critical core defect, unexplained flaky critical test or unaccepted critical dependency vulnerability remains.
- Required PostgreSQL migrations, lint/type checks and frontend build succeed.
- Overall backend coverage target is at least 80%; decision-engine branch coverage target at least 90%. Measure the relevant module scope explicitly. Do not change tests to inflate metrics.
- MVP planning counts: 50+ manual cases, 25+ UI cases, 20+ API cases, 20+ business-rule unit cases, 10+ database cases and all six core E2E journeys. Counts do not replace behavior/requirement coverage.
- Expanded-project goals from the master request: manual 200+, unit 100+, UI 75+, API 100+, SQL 40+, graph 20+, integration 40+, E2E 25+, decision 50+, workflow 30+, ML 25+, security 25+, contract 15+, accessibility 15+, visual 10+, performance 8+, three browsers. These remain goals and may overlap.

## CI execution and release policy

PR pipeline: install locked dependencies; validate configuration; lint/format/type-check backend/frontend; run unit/component tests; start isolated PostgreSQL; apply migrations/seed; start API/frontend and wait for readiness; run core API/SQL/browser smoke/E2E/Newman checks; generate/upload evidence even on failure; run secret/dependency checks; build artifacts and enforce required-suite counts/gates. Introduce lightweight checks as each module lands, then expand; do not invent a working workflow before it exists.

Main/release pipeline adds full core regression, container images, deployment to the authorized demonstration destination and post-release smoke. Scheduled/manual advanced jobs run cross-browser, full regression, load, broader security and model/graph suites after they exist. Do not create schedules in this Phase 0 session. Pin action revisions, minimize token permissions, and keep deployment secrets unavailable to untrusted pull-request code.

Before core acceptance, run a small baseline against the isolated core application: proposed 20 concurrent users, CRUD P95 <500 ms, fast-mock decision P95 <2 seconds, valid-request error rate <1% and zero duplicate committed operations. Record hardware, dataset size, warm-up, load shape, request mix and duration; choose the finite duration from a stable local baseline and retain raw observations. Advanced phases extend this into stress/spike/endurance and graph/workflow workloads. Rebaseline objectives only from measured evidence with an explicitly recorded scope decision. No laptop result establishes production scalability.

## Defect management and traceability

Editable defect records will contain ID/title/module, description/environment/build/browser, preconditions/reproduction steps, expected/actual behavior, severity/priority, reproducibility/assignee/status, screenshot/log/trace, cause/resolution, retest/regression impact and created/updated/closed dates. None are populated as discovered defects in Phase 0.

Severity examples: S1 Critical unauthorized data disclosure or duplicate financial outcome; S2 High incorrect policy outcome or broken core login; S3 Medium non-blocking filter/validation issue; S4 Low cosmetic inconsistency. Priority is independent: P0 immediate release blocker, P1 next urgent fix, P2 planned normal work, P3 low urgency. These are hypothetical classification examples, not observed defects.

Lifecycle: NEW→ASSIGNED→IN_PROGRESS→FIXED→READY_FOR_RETEST→VERIFIED→CLOSED. Failed retest→REOPENED→ASSIGNED/IN_PROGRESS; triage may mark DUPLICATE/REJECTED with a reason, or DEFERRED with accepted risk and a return-to-ASSIGNED path. A developer's FIXED status does not mean QA VERIFIED. Critical defects in core cannot be silently deferred past acceptance.

The editable [RTM CSV](../rtm/requirements-traceability.csv) contains ID, description, priority, module/release, acceptance criteria, planned scenario, manual/automated case IDs, implementation/design/execution/coverage status, defect references and evidence. It includes BIZ, FR and NFR declarations. IDs with `TC-MAN-`/`TC-AUTO-` prefixes are planned scenario records defined by the CSV row, not implemented cases; expand them into granular cases in each phase. This document's detailed TC/AT/E2E designs supplement those rows. Use FR-prefixed module IDs consistently to distinguish functional requirements from BR rules and TC cases.

Initially: ImplementationStatus=PLANNED, TestDesignStatus=PLANNED_SCENARIO, ExecutionStatus=NOT_RUN, CoverageStatus=PLANNED_NOT_VERIFIED; evidence and defect references are blank. Later executions attach build/run/case evidence without overwriting earlier results. Update the RTM and PROJECT_STATE.md at every module/session completion.

## Phase 0 verification boundary

Review the case/rule alignment, exact permissions, zero-income/outage behavior and the mapped scenarios manually. The read-only planning verifier checks files, unique declarations, one RTM row per declared BIZ/FR/NFR ID, planned statuses, local links and balanced Markdown fences. It does not run the cases, render diagrams or approve business requirements. No application report, screenshot, coverage or model metric exists at this point.

## Interview questions

| Level | Question | Answer |
| --- | --- | --- |
| Beginner | Smoke versus regression? | Smoke checks whether the build's critical paths work at all; regression checks that existing behavior survives a change. |
| Beginner | Retesting versus regression? | Retesting reproduces a specific fixed defect; regression looks for collateral failures in related or broader behavior. |
| Intermediate | Why not sleep five seconds after every action? | Fixed sleeps are slow and unreliable; wait for observable page/network/readiness conditions with a bounded timeout. |
| Intermediate | Why can a rollback fixture fail to clean a UI test? | The application commits through a separate database connection; the test client's transaction cannot roll it back. Use run-scoped committed-data cleanup or a disposable database. |
| Advanced | Why can 90% branch coverage still miss a decision defect? | Coverage shows executed branches, not correct expected values or complete combinations. Priority/equality tables, independent oracles and optional mutation checks address different risks. |
| Advanced | What should a mandatory-provider outage test prove? | It proves uncertainty remains visible, required evidence is not fabricated, bounded retry/resume is safe and no automatic approval/rejection results solely from the outage. |
