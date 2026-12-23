# Phase 9 manual testing and exploratory evidence

Maintenance note,23 December2026: the current workbook adds26 NOT_RUN Phase12 graph designs, bringing it to130 planned cases. The earlier104-case [Phase11 baseline](manual/phase-11-baseline-test-cases.csv) is preserved; the Phase9 execution statements below remain historical and no human result was added.

This phase supplies an editable manual QA pack for the synthetic loan demonstration through Phase 8. It contains **104 planned cases**: 84 requirement-level charters and 20 focused cases. Every human case starts **NOT_RUN**, with blank actual result, execution date and execution evidence. Requirement-level charters are planning coverage; they do not replace the additional focused cases needed for complete acceptance.

The separate agent-guided browser exploration discovered one actual display defect, BUG-09-001, corrected and verified locally. Its journal explicitly records `AGENT_GUIDED_INTERACTIVE` and `human_manual_execution=false`. No human tester or product owner has executed or accepted these cases. [Verification](phase-9-verification.md) records the observed scope and limitations.

## Objectives and scope

Check the understandable applicant journey, owner authorization, exact financial/rule boundaries, safe failure behavior and honest evidence provenance. In scope are the implemented registration/session/profile, product, draft, calculation, generated KYC and synthetic decision contracts, plus editable test design, RTM, defect management and evidence review. Use the requirements and approved business rules as the oracle, independently of implementation output.

Manual review resolution, staff queues, notifications, full dashboard reporting, graph/workflow/model features, external providers, deployment, measured performance, recovery guarantees and cross-browser acceptance depend on later phases. Their requirement-level charters are planned and marked with a dependency; a missing planned capability is not automatically a discovered bug. Read the scoped guide before running any broad charter whose implementation is PARTIAL.

## Deliverables and maintenance

- [Editable test cases](manual/manual-test-cases.xlsx): Test cases, initially empty Human execution log, and four Exploration charters sheets.
- [Editable actual defect register](manual/defect-register.xlsx): actual bugs and lifecycle annotations; no hypothetical bugs entered as discoveries.
- [Editable RTM](manual/requirements-traceability.xlsx): all 84 requirements with real planned case IDs.
- Canonical [cases CSV](manual/test-cases.csv), [human execution log](manual/execution-log.csv), [defects CSV](manual/defects.csv), [history CSV](manual/defect-history.csv), [charters CSV](manual/charters.csv) and [RTM CSV](../rtm/requirements-traceability.csv).

Open the XLSX files in Excel or LibreOffice. Freeze panes, filters, wrapped text and supported status/priority dropdowns assist editing. Increase row height to read long charter clauses. All cells are stored as literal strings; no formulas or macros are supplied. A workbook may be edited and saved as a dated execution copy. **Rebuilding overwrites the three derived workbooks.** Preserve edited copies, then reconcile reviewed edits into the corresponding UTF-8 canonical CSV sheet before rebuilding. Export one sheet at a time; retain exact headers and stable IDs. Do not silently replace a previous execution: append a new execution-log row for each attempt and keep the dated workbook/evidence.

```powershell
# Validate only; does not overwrite workbooks.
& 'D:/Anaconda/python.exe' scripts/build_manual_workbooks.py
# Explicitly regenerate the three derived workbooks from reviewed CSV sources.
& 'D:/Anaconda/python.exe' scripts/build_manual_workbooks.py --write
```

The standard-library builder adds no dependency. It checks unique IDs, defined requirements/RTM links, required design fields, status/evidence consistency, defect references, CSV formula hazards and workbook ZIP/XML integrity. These structural checks do not prove that Excel opened the files or that every acceptance clause has enough focused tests. Excel/LibreOffice interactive editing is itself a pending human QA case, TC-MAN-09-QA-TRACE.

## Environment, tools and synthetic data

Use Windows, local PostgreSQL 18 on port 55432, the isolated test API8001 and UI5173, and installed Microsoft Edge. Record actual versions, viewport, UTC time, `/api/v1/system/version`, source hash and seed policy/product versions at each execution; the current development version alone cannot identify an uncommitted build. Never target production. Python/Pytest, Playwright, HTTPX and guarded PostgreSQL reads support independent evidence; the manual case result still requires a named human executor.

Create unique example.test applicants A/B in separate browser profiles. Generate passwords privately. Use only the application's unchanged generated document templates and unique SYN-ID references. For simulation/recovery, obtain the specifically permitted/assigned test role through the guarded local setup; an Administrator role does not imply underwriting access. Keep mock controls in the test target. Never include passwords, cookies, auth links/tokens, private document bytes or signing keys in screenshots/reports. Crop captures away from credential forms. Retain only sanitized evidence under a session directory and remove only that run's fixtures using the guarded helpers.

## Entry, execution and exit criteria

Entry: dependencies for the selected case exist; isolated target/role/seed versions are confirmed; a current frontend build and required regression gate pass; expected results and independent numeric examples are prepared; ports are available; data cleanup and sensitive evidence controls are understood. A failed entry dependency stops that case. Record BLOCKED with the missing dependency during a real attempt; leave unattempted cases NOT_RUN.

Record one execution-log row per attempt with human executor, `HUMAN_MANUAL` mode, UTC date, build, browser/environment, actual behavior, status and evidence path. Copy the latest reviewed result into the catalog only with its evidence. PASS means observed behavior met every expected clause; FAIL requires exact deviation and an actual defect reference; NOT_APPLICABLE requires a reviewed scope reason. Never inherit PASS from a related automated test. Agent journals and automated XML reports remain separate evidence modes, even when they exercise the same scenario.

Phase 9 deliverable exit: readable editable artifacts, all requirement planning links defined, design/evidence checks passing, observed exploration and actual defects recorded, focused change regression passing, and owned fixtures/services cleaned. Human acceptance exit remains pending: the agreed critical manual cases must be executed, failures triaged, required regression green, no unresolved S1/S2 core defect, and product/QA review recorded. An agent-verified fix is not product-owner closure or complete requirement acceptance.

## Design techniques and order

Run owner/session isolation and submission integrity first, followed by KYC validity/provider recovery, financial/decision boundaries, then UI usability and broad later-module charters. The focused cases specify equivalence partitions, equality neighbors, decision tables, state transitions, negative inputs, error guessing and risk-based exploration. The 3x3 category/format sample explicitly covers all pairs for those two factors only; it is not a general browser/device pairwise claim. Property-based manual examples check scaling, deterministic repeated outcomes and one-effect replay; they are examples rather than generated property-test coverage.

Use independently computed zero-rate EMI (1200/12=100), exact credit599/600/601, DTI49.99/50/50.01, and approval score749/750 crossed with DTI35/35.01. A displayed rounded DTI is not an exact decision input. Use the published ordered guard policy rather than assuming a financial threshold overrides earlier KYC/fraud/provider guards. The mandatory six end-to-end families remain separately traceable: approval, policy rejection, manual-review resolution, provider recovery, duplicate submission and unauthorized-resource access. Manual-review resolution is a future dependency; reaching MANUAL_REVIEW is not resolution.

## Exploration and responsibilities

Four charters define missions, risks, data, dependencies and proposed timeboxes. Timeboxes are planning estimates, not measured execution durations. CH-09-01 has agent expiry observations; CH-09-02 has a second-owner case GET only. Keyboard/mobile and decision-boundary human exploration remain planned. The aborted first harness session is retained as an infrastructure/input failure with no application observation.

The implementing agent maintains local artifacts and records agent observations. A future named human QA executor owns manual results; QA/product reviewers own scope and acceptance; the assigned developer owns fixes; an authorized environment maintainer owns test setup and guarded role assignment. These human assignments are pending. No external message, issue assignment or publication occurred.

Suggested sequence: review design and data before execution; run critical cases and save each attempt; triage actual deviations; fix and independently retest; reconcile CSV/Excel/RTM; obtain human review. Schedule depends on availability of testers and later capabilities; no date or approval is invented. Release, security/load/accessibility and recovery assurance remain separate later work.

## Defect management

Severity describes impact: **S1 Critical** means systemic unauthorized disclosure or corrupted financial outcomes; **S2 High** means a core journey or authorization control fails with no safe workaround; **S3 Medium** means a material function is impaired with a practical workaround; **S4 Low** means wording/layout or another limited-impact issue without incorrect persisted decision/data. BUG-09-001 is S4: the UI incorrectly describes content removal while authorization and expiry blocking remain intact. Priority is independent: P0 immediate containment, P1 next essential fix, P2 normal queue, P3 low urgency. A high-impact ownership bug would normally be P0/P1; this local wording correction is P2.

The normal lifecycle is NEW → ASSIGNED → IN_PROGRESS → FIXED → READY_FOR_RETEST → VERIFIED → CLOSED. Only a reviewer with closure authority should close a verified issue. A failed retest follows READY_FOR_RETEST/VERIFIED → REOPENED → ASSIGNED/IN_PROGRESS. NEW or triaged issues may become DUPLICATE (link canonical issue), REJECTED (evidence/reason) or DEFERRED (scope/owner/review condition); deferred issues return to ASSIGNED. A rejected/duplicate issue can reopen with new evidence. Never use DEFERRED to hide an unaccepted critical defect.

Record exact reproducible steps, expected versus actual, severity/priority, build, environment/browser, owner, sanitised evidence, root cause, resolution, retest and regression impact using the spreadsheet fields. Preserve discovery evidence after a fix. For BUG-09-001, intermediate workflow states were reconstructed retrospectively and have no invented transition timestamps. Discovery and final observations have journal times. Status VERIFIED refers explicitly to agent retesting; Closed date stays blank pending human review.

Risks: broad charters can conceal missing focused coverage; test-only mocks cannot establish real provider reliability; local Edge cannot establish three-browser/accessibility acceptance; duplicate developer/agent execution is not independent human sign-off; UTC expiry and asynchronous page loading can mislead an observer. Mitigate with explicit dependency/mode fields, independent oracles, stable observations, immutable dated evidence and honest scope labels.
