# Phase 0: Requirements and Project Planning

> **Historical planning baseline, 29 November 2026.** The user instructed continuation into Phase 1, whose local foundation was verified on 30 November. Statements/checklists below describe the original planning stage. Consult [current project state](../../PROJECT_STATE.md) and [scoped execution evidence](../testing/phase-1-verification.md) for implemented versus pending work; current implementation/verification progress is tracked in the RTM, without treating partial evidence as full acceptance.

Project: **Automated Loan Decisioning QA Framework**. Suggested product name: **LoanQuality AI**.

Prepared: **2026-11-29, Asia/Calcutta**. Status: **Planning artifacts prepared; owner review pending**. No application feature, installed dependency, API or database is claimed complete.

## Objective and prerequisites

Turn the master request into a reviewable specification for two interconnected systems: a synthetic loan decisioning platform and an independently executable QA framework. The QA framework is the main project contribution. Agree on what the first release must demonstrate, what it will test, and which advanced features follow it.

Phase 0 requires only the supplied request and a readable/writable project folder. The workspace was inspected and was empty at the beginning of this session. Windows 11, VS Code, PowerShell and 16 GB RAM are user-reported context; their installation and hardware details have not been checked. Python, Node, Git, Docker, PostgreSQL, Neo4j and Postman remain unverified. No package installation is required to read the plan.

## Twenty requested deliverables

| # | Deliverable | Where to review |
| --- | --- | --- |
| 1 | Complete project overview | [Requirements, sections 1–3](01-requirements.md) |
| 2 | Problem statement | [Requirements, section 1](01-requirements.md) |
| 3 | Business requirements | [BIZ requirements](01-requirements.md) |
| 4 | Functional requirements with unique IDs | [FR requirement tables](01-requirements.md) |
| 5 | Non-functional requirements | [Measurable NFR objectives](01-requirements.md) |
| 6 | User roles and permission matrix | [Five-role matrix](01-requirements.md) |
| 7 | MVP versus advanced classification | [MoSCoW scope](01-requirements.md) |
| 8 | System architecture diagram | [Editable Mermaid and sixteen layers](05-architecture.md) |
| 9 | Application execution flow | [Application sequence and authentication flow](05-architecture.md) |
| 10 | QA automation execution flow | [QA strategy and flow diagram](03-qa-strategy.md) |
| 11 | Initial database ER diagram | [Relational/advanced domain design](02-domain-design.md) |
| 12 | Initial API contract overview | [Versioned endpoint and error contracts](02-domain-design.md) |
| 13 | Decision engine rules | [Prioritized BR rules and financial contract](02-domain-design.md) |
| 14 | Initial test strategy | [Independent QA strategy](03-qa-strategy.md) |
| 15 | Initial risk register | [Delivery plan, R01–R16](04-delivery-plan.md) |
| 16 | Work breakdown structure | [Delivery plan, W01–W17](04-delivery-plan.md) |
| 17 | Thirty-day implementation plan | [Delivery plan and editable Gantt](04-delivery-plan.md) |
| 18 | Requirement Traceability Matrix template | [Populated planning CSV](../rtm/requirements-traceability.csv) and [QA column guidance](03-qa-strategy.md) |
| 19 | Acceptance criteria | [Per-requirement criteria](01-requirements.md), [QA gates](03-qa-strategy.md), and checklist below |
| 20 | Definition of Done | [Core and phase acceptance](04-delivery-plan.md) and checklist below |

This document is the reading order and phase guide. The linked files contain the complete working planning material; there is no application source dump to execute in Phase 0.

## Concepts to understand

| Concept | Meaning here |
| --- | --- |
| Requirement | A capability or quality objective with an ID and an observable acceptance condition. |
| Functional vs non-functional | What the system does versus how reliably, securely or efficiently it behaves. |
| API-first | Define the browser/server contract and error behavior before coupling UI to implementation. |
| Modular monolith | One backend deployment with clear internal module boundaries. |
| Independent QA | Tests operate through public contracts and isolated database access; they do not import the decision implementation to decide the expected result. |
| RTM | A mapping from requirements to planned tests, execution evidence and defects. A mapped test is not automatically a passed test. |
| State vs outcome | Technical progress/failure is separate from an approved/rejected/review business result. |
| Snapshot and version | An immutable record of the facts and policy used, so a future edit cannot rewrite history. |
| Idempotency | Repeating the same submission does not repeat its financial effects. |
| Acceptance gate | Evidence required before starting dependent work; not a calendar deadline. |

## Design decisions proposed for review

1. Begin with React/TypeScript, FastAPI and PostgreSQL; keep the QA project independent. See [ADR 0001](../architecture/adr-0001-modular-monolith.md).
2. Complete Levels 1–2 before substantial Neo4j, workflow-builder or ML work. Include only their core prerequisites now: synthetic KYC, baseline fraud signals, minimal review resolution and versioned evidence.
3. Use backend-authoritative Decimal financial calculations, explicit rounding and configurable educational limits. All amounts are INR in the initial release.
4. Preserve the prompt's decision priority: invalid/unavailable/uncertain evidence routes to validation, retry or review before verified credit/DTI rejection rules; only fully verified low-risk cases auto-approve.
5. Keep five roles with resource ownership and staff assignments. Final manual resolution additionally requires an explicit reviewer capability. Administrator does not imply underwriting authority.
6. Use short-lived HttpOnly access cookies, rotating refresh sessions, backend revocation/account checks and explicit CSRF/origin protection. Never persist long-lived tokens in JavaScript storage.
7. Run bounded synchronous processing in the core; introduce durable execution before any asynchronous acceptance contract. PostgreSQL is authoritative; graph synchronization is deferred and eventually consistent.
8. Treat every coverage, test-count, latency and recovery value as a proposed target until there is actual evidence.

These are reviewable assumptions, not additional approved phases. Changes are recorded against affected requirement IDs before implementation.

## Exact files created and their purpose

All paths are relative to `D:\Automated Loan Decisioning QA Framework`. Action for every row is **Create**; existing application files were not replaced.

| File path | Purpose / dependencies | Verification |
| --- | --- | --- |
| `README.md` | Entry point; links to the planning pack and state. No runtime dependency. | Open the links and read current limits. |
| `PROJECT_STATE.md` | Resume work accurately; records completed artifacts versus pending review/setup. | Check it against actual files and verification results. |
| `CHANGELOG.md` | Record the planning baseline and later scope changes. | Confirm no unimplemented feature is listed as delivered. |
| `documentation/planning/00-phase-0.md` | This phase guide and twenty-deliverable index. | Check the index against linked documents. |
| `documentation/planning/01-requirements.md` | BIZ/FR/NFR IDs, permissions and scope. | Review acceptance criteria and unique IDs. |
| `documentation/planning/02-domain-design.md` | Financial rules, states, ERDs, API proposal and invariants. | Review exact boundaries, failure behavior and immutability. |
| `documentation/planning/03-qa-strategy.md` | QA execution, manual cases, evidence and CI gates. | Check that tests are independent and all results remain NOT RUN. |
| `documentation/planning/04-delivery-plan.md` | Charter, stakeholders, WBS, risks, dependencies and schedule. | Check the core gate precedes advanced work. |
| `documentation/planning/05-architecture.md` | Component/sequence diagrams, layers, auth/transactions and dependency rationale. | Review consistency with the domain and QA documents. |
| `documentation/architecture/adr-0001-modular-monolith.md` | Explain the architecture choice and its trade-offs. | Confirm proposed status until owner review. |
| `documentation/rtm/requirements-traceability.csv` | Spreadsheet-friendly requirement/test mapping. Depends on IDs in the requirements document. | Run the verifier; review scenario relevance manually. |
| `scripts/verify-phase0.ps1` | Read-only structure, link and traceability verification using PowerShell. | Run the command below and inspect exit status. |

No environment variables, dependency files, lock files, database tables, migrations or running endpoints are created during this phase. The planned schema and synthetic request examples are in the domain design. A full per-endpoint OpenAPI contract is implemented and verified in the relevant backend phases.

## Review and verification instructions

**Working directory:** project root. **Shell:** PowerShell. The files already exist; do not recreate the project directory.

```powershell
Set-Location -LiteralPath 'D:\Automated Loan Decisioning QA Framework'
Get-Content -LiteralPath '.\README.md'
Get-Content -LiteralPath '.\PROJECT_STATE.md'
& '.\scripts\verify-phase0.ps1'
```

`Set-Location` selects the existing project directory, including its spaces. `Get-Content` reads the entry point and current state. The call operator `&` executes the repository's read-only verification script. The verifier checks required files, duplicate BIZ/FR/NFR IDs, complete one-row-per-requirement RTM mapping, no premature pass/implementation claims in RTM fields, and local Markdown file links. It does not install software or start an application. Successful completion exits with code 0 and prints the observed counts; a failed check throws a descriptive error.

For diagram review, open the Markdown preview in your editor or a Mermaid-compatible viewer. The sources remain editable inside fenced `mermaid` blocks. Structural checks do not establish that a diagram renders; rendering and owner review are separate manual checks.

Read `01` for scope, `02` for rules/contracts, `03` for QA, `04` for delivery, and `05` for architecture. Open the RTM CSV in a spreadsheet with UTF-8 encoding; `PLANNED`, `NOT_RUN`, and blank execution evidence are intentional. Do not replace them with PASS until a recorded test run supports it.

### Troubleshooting

| Symptom | Action |
| --- | --- |
| PowerShell cannot find a file | Re-run `Set-Location` above and use `Get-ChildItem -LiteralPath '.\documentation\planning'`; preserve the quotes around paths with spaces. |
| Script execution is blocked by policy | Read `Get-ExecutionPolicy -List`. Do not change machine policy. If permitted by your organization's policy, use the current-process command `powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\scripts\verify-phase0.ps1'`; this only affects the child PowerShell process. Otherwise perform the listed checks manually and record that automated verification was blocked. |
| Mermaid source appears as text | Use a Mermaid-capable Markdown preview. No database or frontend package is needed for reviewing the source. |
| CSV opens in a single column | Import it as UTF-8 comma-delimited text. Fields are quoted to preserve commas. |
| Verifier reports mismatched IDs | Fix the named requirement or RTM row together; preserve IDs already used by tests and evidence. |
| Expected API example does not run | APIs are planned only. Phase 1 begins after review and later modules implement the contract. |

Security during planning: keep examples synthetic, store no secrets or real identity documents, and do not publish private reports. Performance during planning: no background service, container or browser binary is required. The future 20-user/latency objectives will be measured under a documented workload, not inferred from this plan.

## Acceptance criteria and Definition of Done for Phase 0

- [ ] All twenty requested planning deliverables are present and internally consistent.
- [ ] Every business/functional/non-functional requirement has a unique ID and planned verification mapping.
- [ ] Ownership, assignments, manual decision privilege and applicant credit input boundaries are understood.
- [ ] Decision priority, equality thresholds, zero income, rounding, version pinning and failure handling are reviewed.
- [ ] Core/advanced scope and the relocation of graph work beyond the core release gate are accepted.
- [ ] The risk/dependency register and estimated schedule are reviewed, with any changes recorded.
- [ ] Structural verification results are recorded in PROJECT_STATE.md; application tests are accurately marked not run.
- [ ] Owner review is recorded before Phase 1 starts.

Artifact preparation and structural checks can finish in this session. Phase 0's review gate remains open until the project owner reviews this material. This boundary comes directly from the supplied master request, section 72: **"Phase 1 only after the planning requirements have been reviewed."** Section 58 also requires verification or an explicitly approved documented exception before advancing.

## Git commands for the reviewed planning baseline

Git installation/repository initialization are Phase 1 tasks and have not been performed. **After Git is verified and the repository is initialized**, run these from the project root:

```powershell
git status --short
git add -- README.md PROJECT_STATE.md CHANGELOG.md documentation scripts/verify-phase0.ps1
git diff --cached --stat
git commit -m 'docs: establish Phase 0 requirements and QA plan'
```

`status` shows pending files, `add` stages the explicit planning paths, `diff --cached --stat` lets you check the staged scope, and `commit` records the reviewed baseline locally. Configure `.gitignore` and inspect staged content before the first commit in Phase 1. After the user-owned GitHub repository/remote is set up, `git push -u origin main` publishes that branch; do not run it against an unknown remote. No commit or push has been performed in Phase 0.

## Phase-specific interview questions

| Level | Question | Answer |
| --- | --- | --- |
| Beginner | What is the difference between a test case and a test result? | A case specifies data, steps and expected behavior. A result records what actually happened in an identified run. |
| Beginner | What does MoSCoW mean? | Must, Should, Could and Won't Have in the current release; it makes scope priorities explicit. |
| Intermediate | Why write the RTM before automation? | It exposes untested requirements early and preserves the link from business behavior to later evidence. |
| Intermediate | How would you test exactly 35% projected DTI? | Construct a deterministic input where debt plus independently calculated EMI gives exactly the boundary, then test just below/equal/above without prematurely rounding the ratio. |
| Advanced | How does QA stay independent if it also checks SQL? | Tests use a configured, isolated database client for persistence assertions, not application repositories or the production decision implementation as their expected-value oracle. |
| Advanced | Can a structural planning check approve the phase? | It can find missing links, duplicate IDs and mapping gaps. It cannot approve business rules or substitute for owner review. |

## Next action after review

Phase 1 starts with read-only Windows/hardware/tool inventory and official compatibility checks. It then chooses exact compatible versions, explains installation commands, creates separate environments and lock files, verifies PostgreSQL, scaffolds health/frontend connectivity, and runs initial smoke checks. It will not assume that a tool exists or that an installation succeeded. No installation steps are authorized by a successful Phase 0 structure check alone.
