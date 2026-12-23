# Phase 8 verification record

Final gate and handoff: **16 December 2026, Asia/Calcutta**. **scripts/verify-phase8.ps1 completed with exit code 0.** This verifies the scoped synthetic risk/decision implementation; it does not accept the full lending platform.

## Final observed results

| Check | Result | Artifacts |
| --- | --- | --- |
| Backend | **490 passed**, zero failures/errors/skips; 81.60 JUnit seconds. | backend/reports/phase8-backend.html and .xml |
| Independent PostgreSQL | **26 passed**, zero failures/errors/skips; 1.68 seconds. | qa/reports/phase8-database.html and .xml |
| Independent live HTTP | **50 passed**, zero failures/errors/skips; 21.12 seconds. | qa/reports/phase8-auth-http.html and .xml |
| Installed Edge browser | **33 passed**, zero failures/errors/skips; 111.98 seconds. | qa/reports/phase8-browser.html and .xml |
| Build/static | TypeScript/Vite: 2,364 modules; backend Ruff lint/format: 75 files; strict MyPy: 68; scoped QA/runner Ruff lint/format: 20. Both pip checks and top-level npm graph passed. | Final gate output, unchanged dependency locks. |
| Database | Both at 0006_policy_publication_keys, both drift checks clean; 28 application tables plus Alembic. | Guarded migration/handoff output. |

**599 distinct passing cases**, up from Phase 7's 481: 102 added backend cases, 13 independent HTTP cases and three browser journeys. The 26 SQL cases remain a baseline regression; new policy/runtime/encryption/evidence assertions live in the independent HTTP and backend integration suites. Focused reruns, including six affected filter/decision/loan browser rechecks, are excluded from the total. No new destructive downgrade/reset/rebuild was run.

Run from project-root PowerShell with locked dependencies and current migrations/seeds installed:

```powershell
& './scripts/setup-local.ps1' -PythonExe 'D:/Anaconda/python.exe'
& './scripts/verify-phase8.ps1'
```

Keep ports 8001/5173 free. The verifier owns its test API/frontend children and stops them. It requires the isolated local PostgreSQL target and uses fresh absolute temp/cache paths, ephemeral test signing/rate scopes and private local mail capture. Persistent credentials/keys are preserved. For first setup, use the [Phase 8 guide](../decisions/phase-8-risk-and-decisions.md).

## Engine and policy evidence

[89 engine cases](../../backend/tests/test_decision_engine.py) cover the initial decision table, exact credit/DTI equality neighbors, rejection precedence when multiple rules match, mandatory zero/missing-data/KYC/fraud guards, technical failure without business outcome, risk categories and maximum fraud signals. Very large cent-valued income/payment cases straddle the exact 35% threshold while sharing a rounded display. A hostile Decimal context does not change the result or leak context.

Typed predicates exercise equality, inequality, ordering, membership, null checks, all/any/not groups and fallback. Invalid fields/operators, wrong types, forged outcomes, duplicate IDs/priorities, unsafe operands, missing fallback and excessive depth fail closed. Published approvals must retain compatible ordered credit/DTI rejection guards. Candidate simulation may evaluate other criteria without publishing them. Canonical definition checksums, JSON roundtrip, explicit timestamps and original-version replay make deterministic results inspectable. These cases are not a coverage-percentage or mutation-testing claim.

[Ten API integration cases](../../backend/tests/test_decision_api.py) use actual PostgreSQL and HTTP application boundaries. They verify automatic approval using mock facts despite a zero declared income; credit/KYC priority matrices; persisted attempts and absence of a business row on technical failure; assignment/permission checks; explicit recovery; original failed-key 503 replay after recovery; policy publication/version/key behavior; hypothetical simulation with no loan/decision; and old-policy replay after a newer conservative policy is published.

The final read-consistency regression models an active list row obtained before finalization alongside a newly committed outcome. It verifies that the older row does not acquire a contradictory later outcome. Own detail reads now take short actor/application locks, and active list rows do not fetch a newer immutable decision. This is a modeled stale-row regression with real persisted data, not a claimed concurrent read stress test.

## Committed concurrency and recovery

[Three committed concurrency cases](../../backend/tests/test_decision_concurrency.py) use separate PostgreSQL transactions and controlled provider pauses:

1. A second same-key submission returns evaluation_in_progress while the first provider is paused. The first completes, original replay is identical, and exactly one execution/outcome exists. The second request finishes before provider release, establishing that external waits do not hold actor/application locks.
2. An expired active claim is recovered by a separately assigned evaluator while the old provider remains paused. Recovery commits a new approval; releasing the old provider returns its preserved technical failure and cannot overwrite the new decision. Two executions retain FAILED/COMPLETED, with one business outcome.
3. Account deactivation commits while its provider is paused. After release, the old actor receives 401, the execution becomes FAILED and no business outcome exists.

Assignments are checked after acquiring the application lock, and finalization rechecks live actor/assignment, state, claim/lease and KYC revision/expiry. The evidence endpoint returns the assigned evaluator's current application revision/ETag for recovery. The owner helper checks target/evaluator/state/lease and audits configuration without granting roles. Its operator command is documented; no standing evaluator/admin was created. Long-running stress, abrupt host-loss recovery, full manual-resolution workflow and operational recovery timing remain unverified.

## Independent HTTP and browser evidence

[13 independent decision HTTP cases](../../qa/tests/auth/test_decisions.py) import no backend code. Handwritten expectations cover scores 599/600/749/750, missing KYC before low-credit rejection, fraud before rejection, zero mock income and high DTI. They obtain documents through the public API, set only guarded test-owner provider controls, compare persisted facts/outcomes, verify original replay and inspect public redaction. Each CREDIT/INCOME/FRAUD outage records bounded attempts and no business decision. Runtime mutation denials, actual runtime policy publication/replay and owner-level immutable-payload rejection are checked separately. Existing 37 HTTP cases run alongside them.

[Three new browser journeys](../../qa/tests/frontend/test_decision_pages.py) register/verify/sign in, save the five-step application, generate/upload/verify synthetic evidence, and submit through the portal. Controlled score 760 produces APPROVED, 599 produces REJECTED, and a credit-provider 503 produces recorded PROCESSING_ERROR without an outcome or duplicate retry button. Reload preserves the server result. Assessed values distinguish mock credit/income from declared finances, and all new outcome/error statuses can be filtered in the application list. The six affected decision/loan browser cases also passed a focused recheck while the filter integration was finalized; the final full suite includes their assertions.

The earlier browser journey now expects missing-evidence MANUAL_REVIEW and can withdraw it without deleting the decision. Financial snapshot, KYC/download, desktop/mobile account and shared-session regressions remain included. Screenshots use phase-specific names so later runs do not overwrite earlier-phase images. The actual `qa/reports/phase8-assessment-approved.png` was visually inspected; it shows mock score 760, income INR 60,000, frozen declared debt INR 5,000, payment INR 8,884.88 and rounded DTI 23.14% alongside the separate frozen declarations. No entered credentials appear. Full visual/accessibility acceptance and other browsers remain unverified.

## Defects, failures and corrections

- The first assessment integration supplied a bare application UUID to a mock interface that requires a SYN-ID subject. The corrected request uses a pinned synthetic subject. The one-failure report remains `backend/reports/phase8-decision-api-failed-initial.*`.
- The next integration run had seven passes/one failure: policy publication tried to reuse idempotency_requests, whose resource_id FK belongs to loan applications. Additive 0006 places author-scoped keys on immutable policy rows. The applied 0005 and earlier loan idempotency history were preserved. The failed report remains `phase8-decision-api-failed-policy-scope.*`.
- Two larger HTTP gate attempts reached the shared loopback registration and email-verification quotas after 31 passes/one failure. Reports remain `qa/reports/phase8-auth-http-failed-registration-limit.*` and `phase8-auth-http-failed-verification-limit.*`. The fixture now resets only seven named IP buckets derived from the owned runner's ephemeral signing secret, after live API/database guards and between independent cases. Production settings, identity buckets and all within-case rate-limit behavior remain intact. Corrected HTTP and full-gate runs passed.
- Review tightened approval-policy publication against the catalog's 600 score floor/50% DTI cap, added fresh assigned revision metadata, corrected assignment read order and removed active-row/new-outcome read mixing. Those are review-driven fixes; an unobserved failing test run is not claimed for them. Their final unit/integration/concurrency checks passed.

Failed and focused runs are retained rather than added to final pass totals. No exception/failed write is treated as committed evidence. No real provider call or external message occurred.

## Final isolation, traceability and limits

A bounded scan of **24 Phase 8 HTML/XML artifacts**, including failed/focused reports, found no configured URLs/database passwords/signing/mail/document keys, known backend/QA fixture passwords or JWT-shaped strings. It is not a full secret audit. Private ignored local mail captures intentionally hold synthetic verification/reset tokens.

Final guarded database reads found zero users, applicants, loans, finance/history/idempotency/session/token/outbox, KYC/control, execution/decision/provider-attempt and assignment rows in both databases. Each retains five roles, 25 permissions, five products and one checksum-checked reviewed seed policy. Eighteen runtime privilege assertions and three immutable triggers were checked per database. Existing anonymous audit/HMAC counters remain. Owned ports 8001/5173 were free and the project cluster was stopped with data/catalog/keys preserved.

The [RTM](../rtm/requirements-traceability.csv) has **84 rows: 54 PARTIAL, 30 PLANNED**. Business journey/arithmetic/accountability, baseline risk/fraud and five decision rows gain scoped evidence. Existing loan/product/financial/audit evidence is extended. No whole requirement is accepted and no automated run is presented as a completed manual test case.

Only installed Edge on Windows was exercised. Existing debt is explicitly a frozen declaration, and all provider facts are controlled mocks. Manual-resolution override/work queues, policy administration pages, real providers/identities, outcome notifications, payments, backup/restore/RPO/RTO, production security/load, coverage percentages, sustained stress, full accessibility, other browsers, cross-platform CI, deployment and graph/workflow/ML remain pending. See [ADR 0005](../architecture/adr-0005-versioned-synthetic-decisions.md) and the [implementation guide](../decisions/phase-8-risk-and-decisions.md). **Phase 9 manual/exploratory testing is next.**
