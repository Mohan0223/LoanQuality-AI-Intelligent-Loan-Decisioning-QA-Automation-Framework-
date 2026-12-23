# Phase 0 delivery and project management plan

> **Historical planning baseline, 29 November 2026.** The user instructed continuation into Phase 1, whose local foundation was verified on 30 November. Statements/checklists below describe the original planning stage. Consult [current project state](../../PROJECT_STATE.md) and [scoped execution evidence](../testing/phase-1-verification.md) for implemented versus pending work; current implementation/verification progress is tracked in the RTM, without treating partial evidence as full acceptance.

Status: PLANNED, awaiting review. Prepared 2026-11-29 (Asia/Calcutta). Day numbers are effort estimates, not promised dates.

## Charter and scope

LoanQuality AI is the suggested product name for the **Automated Loan Decisioning QA Framework**, an independent B.Tech educational project. Its central contribution is a reusable, evidence-producing QA framework exercised against a working financial decisioning demonstration. It has no employment, product or architecture affiliation with Provenir.

Success means a learner can reproduce setup, register and authenticate synthetic users, submit a loan application, inspect deterministic explanations, run independent browser/API/SQL tests and inspect genuine CI reports. Success does not require microservices, Kubernetes or a high claimed ML score.

Constraints: Windows 11, VS Code and PowerShell are user-reported; 16 GB RAM is user-reported and unverified. Treat installed tools and services as unknown. Use synthetic data, local provider mocks and no unauthorized external APIs. Prefer a modular monolith and progressive folders. Do not install software during Phase 0.

MVP scope is Levels 1 and 2 plus the minimal supporting controls needed to exercise safe decisions: versioned policies/products, simulated KYC, deterministic fraud indicators, basic manual review resolution, audit and controlled deployment. Advanced graph/workflow/ML and enterprise QA follow the core release gate. Detailed MoSCoW requirements are in [the requirement baseline](01-requirements.md).

## Stakeholders and responsibilities

| Stakeholder | Interest | Responsibility / review |
| --- | --- | --- |
| Student/project owner | Learn, build and demonstrate the project | Approve phase scope and changes; execute or review verification; maintain portfolio claims. |
| Academic mentor/evaluator | Credible academic work | Review requirements, evidence, report and limitations; actual institutional approval is not assumed. |
| Applicant persona | Clear and private application journey | Accept owner-scoped records, usable forms, status and explanations. |
| Loan officer persona | Assigned review work | Review authorized applications and recommendations. |
| Risk analyst persona | Understand risk/fraud evidence | Review authorized assessments and simulations; no implicit final override privilege. |
| Administrator persona | Controlled configuration | Manage users, scoped permissions and versioned configurations; not automatically an underwriter. |
| QA engineer persona | Reproducible quality evidence | Design/run isolated tests and inspect sanitized reports, without broad applicant access. |
| Developer/maintainer role | Working, maintainable modules | Implement, document, investigate failures and preserve reproducible setup. |

These are project responsibilities and simulated user personas, not a claim that a real project team has been appointed.

## Work breakdown structure and dependency order

| WBS | Work package | Prompt phase(s) | Evidence required before dependent work |
| --- | --- | --- | --- |
| W01 | Requirements, architecture and planning | 0 | Cross-checked planning pack and owner review. |
| W02 | Verify Windows/tools, compatible versions, folders, environments and health connectivity | 1 | Captured versions, locked dependencies, frontend/backend/database smoke. |
| W03 | PostgreSQL schema, constraints, migrations, deterministic seeds | 2 | Migration succeeds on empty test database; integrity/rollback validation. |
| W04 | Authentication, sessions and all five roles | 3 | Critical authentication and authorization tests pass. |
| W05 | Accessible frontend design system and applicant journeys | 4–5 | Core forms, errors, drafts, ownership and status render correctly. |
| W06 | Decimal calculations, product limits and decision rules | 6 and 8 | Independent calculation oracles, boundary and priority tests. |
| W07 | KYC, provider mocks and baseline fraud | 7–8 | Synthetic file controls, timeout/schema/failure tests, safe fallback. |
| W08 | Manual cases and RTM maintenance | 9, started during each module | Reviewed cases linked to requirements; no invented actual outcomes. |
| W09 | Independent Playwright/Pytest POM framework | 10 | URL-configured browser smoke and evidence capture. |
| W10 | Postman/API and PostgreSQL validation | 11 | HTTP contracts and real PostgreSQL tests run in isolation. |
| W11 | Basic review, audit, reports and CI | Core subset of 14, 18–19 | Authorized resolution, immutable history, actual artifacts and enforced gates. |
| W12 | Docker, controlled demo, recovery and documentation | 20–22 core subset | Clean startup, release smoke and documented limitations/recovery. |
| W13 | Neo4j, graph projection and reliable synchronization | 12, after core gate | Graph integrity, retries, reconciliation and failure evidence. |
| W14 | Visual workflows and expanded review UI | 13–14 advanced | Validated immutable workflow versions and execution trace tests. |
| W15 | Advisory ML and model testing | 15 | Dataset/model cards, leakage checks and real held-out evaluation. |
| W16 | Advanced contracts, accessibility, visual, security and load QA | 16–17 | Measured, reproducible evidence against authorized environments. |
| W17 | Expanded QA dashboard, observability and academic assets | 18–22 advanced | Genuine imported results, tested recovery and verified report references. |

The prompt's phases are retained as named work packages. Their dependencies govern sequencing: core review/audit tests cannot wait for the advanced workflow UI, and baseline QA begins with each business module. Each phase still requires its own verification record before dependent work. An exception must be explicit and documented; a date arriving is not an exception.

## Thirty-day MVP plan

| Day(s) | Planned work | Checkpoint / deliverable |
| --- | --- | --- |
| 1–2 | Review Phase 0; verify tools and compatibility after approval | Approved requirements; Phase 1 verification and lock-file decisions. |
| 3–5 | PostgreSQL migrations, users, sessions, roles and authentication | Active/disabled account, ownership, expiry and token reuse tests. |
| 6–8 | React forms, products, draft/resume, submit and status timeline | Full synthetic draft journey and responsive validation. |
| 9–11 | Decimal EMI/DTI, snapshots and deterministic decision engine | Approval/rejection/review table and exact-boundary unit tests. |
| 12–13 | KYC files, mock providers and deterministic fraud indicators | Valid verification plus timeout, unavailable and malformed data paths. |
| 14–15 | Manual test pack, RTM and gap remediation | At least 50 manual cases targeted, reviewed critical scenarios. |
| 16–19 | Independent POM browser framework, fixtures and reports | At least 25 UI tests targeted; stable selectors and failure traces. |
| 20–22 | API/Postman and real PostgreSQL validation | At least 20 API and 10 SQL tests targeted; contract/idempotency checks. |
| 23–24 | Minimal review resolution, audit and concurrency/failure journeys | Explicit override permission, one committed result, retained history. |
| 25–26 | Integrate E2E/reports and a small 20-user performance baseline; fix core failures | All six core E2E journeys targeted; measured latency/error evidence; no unexplained critical flakes. |
| 27–28 | GitHub Actions and Docker; migrations and gate enforcement | Locked install, lint/type/build/test jobs and retained artifacts. |
| 29 | Controlled deployment, backup/restore rehearsal and smoke | Record actual environment, recovered version and smoke results. |
| 30 | Core acceptance audit, README, demo and interview evidence | Core Definition of Done assessed from actual artifacts. |

Target at least 20 business-rule unit tests across Days 9–13; test counts are goals and overlapping categories are not summed. If any gate fails, fix it and revise the estimate instead of proceeding with hidden defects.

Change from the supplied example schedule: its Days 23–24 graph work moves to the advanced release. Those days now protect core review, audit and concurrency. This follows the explicit instruction to verify Levels 1 and 2 before substantial advanced investment. Docker/deployment remain later tasks; no cloud resources are provisioned by this plan.

## Milestones and editable Gantt

| Milestone | Estimated effort point | Acceptance |
| --- | --- | --- |
| M0 | End of planning | User has reviewed the concrete Phase 0 artifacts. |
| M1 | Day 5 | PostgreSQL-backed authentication and authorization work. |
| M2 | Day 13 | Core application produces explainable safe decisions. |
| M3 | Day 26 | Independent UI/API/SQL/E2E suites produce real evidence. |
| M4 | Day 30 | Core gates, controlled deployment and reproducible documentation assessed. |

This Mermaid chart uses **2026-11-30 only as an illustrative Day 1**, not an agreed start date. Rebaseline it after planning approval. It estimates calendar days without weekends/holidays removed.

```mermaid
gantt
    title Illustrative 30 day MVP estimate - start date to be confirmed
    dateFormat YYYY-MM-DD
    axisFormat %d %b
    section Planning and foundation
    Planning and tool verification :p0, 2026-11-30, 2d
    Database and authentication :p1, after p0, 3d
    section Application
    Frontend and drafts :p2, after p1, 3d
    Calculations and decisions :p3, after p2, 3d
    KYC and mocks :p4, after p3, 2d
    section Independent QA
    Manual cases and traceability :p5, after p4, 2d
    Browser framework :p6, after p5, 4d
    API and PostgreSQL validation :p7, after p6, 3d
    Review audit and concurrency :p8, after p7, 2d
    End to end and reporting :p9, after p8, 2d
    section Release
    CI and Docker :p10, after p9, 2d
    Demo and recovery verification :p11, after p10, 1d
    Acceptance and documentation :p12, after p11, 1d
```

Estimated extended work after M4: Weeks 5–6 graph/workflow/review UI; Weeks 7–8 advisory ML and contracts; Weeks 9–10 advanced security/load/accessibility/visual checks; Weeks 11–12 monitoring, recovery and academic presentation. These estimates must be revised based on actual core progress and available study hours.

## Initial risk register

Likelihood and impact use Low/Medium/High; these are qualitative planning assessments. A trigger identifies when to act.

| ID | Risk / trigger | Likelihood / impact | Mitigation and contingency | Owner |
| --- | --- | --- | --- | --- |
| R01 | Scope exceeds 30 days; core gates slip | High / High | Preserve Levels 1–2; defer graph/ML/visual editor; revise dates openly. | Project owner |
| R02 | Docker, Neo4j, browsers and IDE exhaust 16 GB RAM | Medium / High | Run core services only; bound workers; add advanced profiles later. Use native PostgreSQL if Docker prerequisites fail. | Developer |
| R03 | Unsupported tool/package combination; install resolver conflict | Medium / High | Check official releases and Python/Node engines before install; lock compatible releases; verify clean install. | Developer |
| R04 | Financial rounding or threshold defect; disagreement with independent expected result | Medium / High | Decimal contract, exact-boundary tables, independent oracles and immutable snapshots. Block core release until resolved. | Developer / QA |
| R05 | BOLA or excessive staff privilege; cross-owner access succeeds | Medium / High | Central scoped authorization, server field allowlists, assignment checks, negative-role tests. | Developer / QA |
| R06 | Provider timeout silently causes approval/rejection | Medium / High | Typed failures, bounded retries, no automatic final decision without required verification. Fault-injection tests. | Developer / QA |
| R07 | Duplicate submission or concurrent review commits twice | Medium / High | Unique scoped idempotency records, optimistic locking, atomic decision writes and concurrency tests. | Developer / QA |
| R08 | Tokens, secrets or uploaded identifiers leak in Git/reports | Medium / High | Synthetic data only; secret ignore rules/scans, redaction, private artifacts and explicit retention. | Developer / QA |
| R09 | UI tests become flaky; hidden pass after rerun | Medium / Medium | Semantic locators, isolated factories, readiness waits, retain original failures/traces; fix critical flakes. | QA |
| R10 | SQLite passes but PostgreSQL migration fails | Medium / High | Dedicated real PostgreSQL CI integration job; do not substitute SQLite results. | Developer / QA |
| R11 | Historical decision changes after policy edits | Medium / High | Immutable published versions, frozen snapshots, append-only decision history and replay tests. | Developer / QA |
| R12 | Neo4j diverges after partial update, later release | Medium / High | Transactional outbox, idempotent upserts, reconciliation and unavailable-data review behavior. | Developer |
| R13 | ML leakage or misleading accuracy claims, later release | Medium / High | Split before learned transforms; held-out evaluation, label/dataset cards, advisory mode and honest reporting. | Developer / QA |
| R14 | Free hosting/resources change or fail | Medium / Medium | Verify provider terms before choice, no cost assumptions; containerized local demonstration is the fallback. | Project owner |
| R15 | Backup exists but restoration is broken | Medium / High | Test restore into a separate database; record restored migrations and actual recovery duration. | Developer / QA |
| R16 | Test cleanup reaches demonstration data | Low / High | Explicit test environment/database identity and run namespace; refuse destructive cleanup outside those bounds. | QA |

## Dependency register

| ID | Dependency | Needed by | Current status / fallback |
| --- | --- | --- | --- |
| DEP01 | Owner review of Phase 0 | Phase 1 | Pending; no setup begins before review. |
| DEP02 | Verified Windows, disk, Python, Node, Git and editor | Environment setup | Unverified. Inspect before proposing installation. |
| DEP03 | Compatible stable versions and locked dependency graphs | Any application install | Not selected. Verify official sources and Windows compatibility in Phase 1. |
| DEP04 | Working PostgreSQL test database and least-privilege roles | Database/API integration | Not configured. Native or Docker setup selected after inspection. |
| DEP05 | Mailpit or equivalent local email simulation | Email verification/reset tests | Not configured; never send to real recipients. |
| DEP06 | Browser binaries for locked Playwright release | Browser testing | Not installed. Install only after Python QA dependency lock. |
| DEP07 | GitHub account, repository and authorized connectivity | Remote CI/release | Unknown; local repository and local test evidence remain possible. |
| DEP08 | Authorized hosting choice, budget and environment secrets | Demonstration deployment | Undecided; assess concrete deployment after local acceptance. |
| DEP09 | Neo4j and tested outbox synchronization | Advanced graph release | Deferred until core gate. |
| DEP10 | Licensed data or reproducible synthetic generator and defined labels | Advanced ML release | Deferred. No trained model or dataset metric exists. |

## Backlog, user stories and sprint estimates

| Story | Priority | User story | Acceptance reference |
| --- | --- | --- | --- |
| US01 | Must | As an applicant, I can verify my account and sign in securely. | FR-AUTH group; critical auth checks. |
| US02 | Must | As an applicant, I can resume an owned draft and submit once. | FR-LOAN group; ownership, validation and idempotency. |
| US03 | Must | As an applicant, I can understand EMI, status and decision reasons. | FR-FIN, FR-DEC and FR-UI groups. |
| US04 | Must | As assigned staff, I can review uncertainty with recorded reasons. | FR-REV group; explicit override grant and concurrency checks. |
| US05 | Must | As an administrator, I can publish versioned product/policy configuration. | FR-PROD/FR-DEC groups; immutable historical evaluation. |
| US06 | Must | As QA, I can run UI/API/SQL/E2E suites independently and see actual evidence. | FR-QA group; all mandatory core gates. |
| US07 | Must | As a maintainer, I can reproduce setup and a controlled release. | FR-OPS group; README, migration and smoke evidence. |
| US08 | Should, advanced | As a risk analyst, I can inspect synthetic graph relationships. | FR-ADV group; graph correctness and availability tests. |
| US09 | Should, advanced | As an administrator, I can publish an executable visual workflow. | FR-ADV group; validation and immutable version tests. |
| US10 | Should, advanced | As a risk analyst, I can inspect evaluated advisory ML predictions. | FR-ADV group; model/dataset cards and measured metrics. |

Sprint estimate: Sprint 1 Days 1–10 foundation and application; Sprint 2 Days 11–20 decisioning, manual tests and independent UI; Sprint 3 Days 21–30 API/SQL/E2E, quality gates and demonstration. Test design and regression accompany every story; the named QA days expand the reusable framework.

Definition of Ready: unique requirement/story, synthetic example, permission scope, acceptance criteria, known dependencies, planned verification and no unresolved blocking design ambiguity. Definition of Done per story: implemented code and migration if needed, reviewed behavior, relevant tests run with preserved evidence, documented failures/limitations, RTM and project state updated. A story with an unverified dependency is not done.

## Change and decision control

Every scope/rule/interface change records date, reason, affected requirement IDs, data migration impact, test impact and owner review. Do not edit historical evidence or silently lower a quality threshold. Preserve a baseline of this plan when approved. Suggested first ADR is [ADR 0001](../architecture/adr-0001-modular-monolith.md).

Current design assumptions requiring owner review: INR-only demonstration; backend-authoritative age/financial calculations; all five roles provisioned but core UI focuses on applicant/admin/assigned review; no real credit providers; scoped explicit override permission; bounded synchronous core processing; advanced graph/workflow/ML after Levels 1–2. No bank policy or legal compliance is claimed.

## Review and acceptance

Phase 0 is ready for review when all twenty deliverables in [the phase guide](00-phase-0.md) exist, requirement IDs/RTM agree, local links resolve, policy priorities match the source request and unresolved decisions are visible. Owner review is required by the user-provided prompt before Phase 1. It has not occurred yet.

The core project is accepted only after running the frontend/backend; verifying authentication/authorization; connecting real PostgreSQL; applying migrations; submitting applications; validating Decimal calculations, rules and states; executing documented manual/UI/API/SQL/E2E checks; generating actual reports; enforcing CI gates; closing critical core defects; and providing reproducible installation instructions. Advanced completion separately requires the relevant graph/workflow/ML/security/performance/monitoring evidence.
