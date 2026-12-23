# Phase 8: synthetic credit risk and decision engine

Updated **16 December 2026, Asia/Calcutta**. This guide describes implementation and local use. [The verification record](../testing/phase-8-verification.md) records actual execution, failures and limits. [ADR 0005](../architecture/adr-0005-versioned-synthetic-decisions.md) explains the endpoint, policy and authority decisions.

## Start and verify on Windows

From project-root PowerShell:

```powershell
Set-Location -LiteralPath 'D:/Automated Loan Decisioning QA Framework'
& './scripts/setup-local.ps1' -PythonExe 'D:/Anaconda/python.exe' -InstallDependencies
& './scripts/migrate-database.ps1' -Environment development
& './scripts/migrate-database.ps1' -Environment test
& './scripts/seed-data.ps1' -Environment development
& './scripts/seed-data.ps1' -Environment test
& './scripts/verify-phase8.ps1'
```

For later starts omit -InstallDependencies. Setup preserves database data and private keys. There are no new Phase 8 dependencies. Revision 0005 adds five tables; 0006 adds policy publication keys without rewriting the already applied revision or the old loan idempotency contract. The head is **0006_policy_publication_keys**, with 28 application tables. Seeds preserve five roles, 25 permissions and five products and add only the reviewed DEMO-POLICY version 1; no account/password is created.

The verifier owns test API port 8001 and frontend port 5173, then stops its children. Keep those ports free and PostgreSQL available. To use the ordinary application, run scripts/start-backend.ps1 and scripts/start-frontend.ps1 in separate project-root terminals. Follow [the authentication guide](../authentication/phase-3-authentication.md) to register/verify synthetic accounts and, when needed, deliberately configure an administrator. Do not create or use real identity documents or bank credentials.

## Applicant workflow

1. Start a saved application and complete its declared applicant, finance and product fields. Monetary inputs remain decimal strings; declarations do not become verified facts.
2. At Synthetic KYC, save the reference and open Manage synthetic documents. Generate unchanged PDF/PNG/JPEG templates and upload the required identity/address/income categories. Run mock verification before submitting if an automatic eligible outcome is wanted. The [Phase 7 guide](../kyc/phase-7-synthetic-kyc.md) explains this workflow.
3. Return to the saved draft, continue to Review and submit, accept the demonstration terms and select Submit application. The portal calls the new submit-assessment endpoint and retrieves the resulting application.
4. Inspect Synthetic assessment, reasons, policy/algorithm version and Assessed values. Mock credit/income, frozen declared debt, server-calculated payment, rounded DTI and KYC state are distinguished. The engine compares the exact ratio rather than the rounded display. The result is an educational mock assessment, not a loan offer.
5. Missing/failed/expired KYC or significant/unknown fraud evidence produces a review indication before credit/DTI rejection. A MANUAL_REVIEW indication does not create an assigned staff task. Owners can withdraw it, preserving the result/history. APPROVED and REJECTED are terminal for this module.

A technical dependency failure records PROCESSING_ERROR, never a business rejection or approval. The portal retrieves that status after the confirmed 503 and does not offer a duplicate applicant submission. A genuinely unconfirmed network response preserves the original key/revision for explicit same-request retry. Reloading discards that in-memory retry reference; inspect the latest application before another action.

The earlier POST /loans/{id}/submit remains a record-only compatibility endpoint. Its old replay still returns its original SUBMITTED response with assessment unavailable, even if a later explicit recovery evaluates the application. It is not the new portal submission path. Old records require assigned recovery and are not silently assessed by GET, restart or replay.

## Initial policy and risk rules

| Order | Condition | Result/reason |
| --- | --- | --- |
| Availability | Required provider unavailable/malformed, KYC service unavailable, stale required evidence or lost/expired claim | PROCESSING_ERROR/503, no business decision. |
| Required data | Zero mock income | MANUAL_REVIEW / ZERO_INCOME_REVIEW, undefined DTI. |
| Required data | Required decision fact missing | MANUAL_REVIEW / MISSING_REQUIRED_DATA. |
| KYC | Effective KYC is not VERIFIED | MANUAL_REVIEW / KYC_INCOMPLETE. Failed KYC does not establish fraud. |
| Fraud | MEDIUM, HIGH or UNKNOWN | MANUAL_REVIEW / FRAUD_REVIEW_REQUIRED. |
| Credit | Mock score <600 | REJECTED / CREDIT_SCORE_BELOW_LIMIT. |
| Projected DTI | Exact ratio >50% | REJECTED / PROJECTED_DTI_ABOVE_LIMIT. |
| Low risk | Mock score >=750 and exact DTI <=35%, with earlier guards passed | APPROVED / APPROVED_LOW_RISK. |
| Fallback | Remaining valid case | MANUAL_REVIEW / MEDIUM_RISK_REVIEW. |

Exactly 600 avoids the low-score rejection; exactly 750 and 35% qualify for the initial approval rule. Exactly 50% avoids DTI rejection. With score 599 and DTI 55%, both rejection predicates match but the credit rule selects the outcome. KYC/fraud review conditions still outrank those rejections.

Credit categories are 750–900 LOW, 600–749 MEDIUM, 300–599 HIGH, absent UNKNOWN. DTI categories are <=35% LOW, >35% through 50% MEDIUM, >50% HIGH, undefined UNKNOWN. Combined classification uses the most severe known credit/DTI/fraud category, and unknown required category remains UNKNOWN. Classification does not bypass mandatory guards or rule priority.

DEMO-FRAUD-1 uses maximum signal score: 0/LOW with no flags; shared synthetic contact/device or inconsistent synthetic facts gives 50/MEDIUM; duplicate synthetic identity gives 80/HIGH. All sorted codes are retained internally. Unknown provider indicators/evidence remain UNKNOWN. Shared contact is checked from a frozen subject reference and scoped current synthetic profile evidence; no other owner's identity is disclosed. Device flags are mock-provider controls; no device fingerprint is collected. None of these signals proves real fraud.

Credit/income/fraud facts come from the controlled DEMO-PROVIDERS-1 adapters. Current defaults are score 760, monthly income 60000.00 and fraud LOW/no flags. They are fixtures, not observations of a real person. Existing monthly debt remains the frozen applicant declaration. Payment is recomputed from frozen principal/rate/tenure using DEMO-FIN-1; declared score/income cannot overwrite provider facts. The current catalog floor is 600; another product floor fails closed until explicit compatibility mapping is added.

## Policy configuration, publication and simulation

Policies contain code DEMO-POLICY, integer version and up to 32 rules. A rule has a unique ID, unique priority, typed condition, APPROVED/REJECTED/MANUAL_REVIEW outcome and coded reason. Only known fields and eq/ne/gt/gte/lt/lte/in/not_in/is_null/not_null operators are accepted. Groups use all/any/not; always is allowed only for the final unconditional manual-review fallback. JSON is bounded to 32 KiB, depth eight and 128 nodes; groups/membership lists are bounded to 16. Types are strict and arbitrary source/eval is rejected.

Example condition:

```json
{"kind":"all","children":[
  {"kind":"predicate","field":"credit_score","operator":"gte","value":750},
  {"kind":"predicate","field":"projected_dti","operator":"lte","value":"35"}
]}
```

DTI threshold operands are decimal strings; credit operands are integers and flags are booleans. Closed status/category values prevent free-text expression injection. Mandatory data/KYC/fraud guards cannot be removed by a candidate policy. A published policy that can approve must retain ordered compatible BR-006/BR-007 rejection guards before every approval: score floor at least 600 and DTI cap at most 50%. Conservative policies without approvals may route cases to review. Simulation can explore other candidate criteria without publishing them.

An authorized policy:manage administrator publishes the next version with an Idempotency-Key. The server supplies author/effective time and stores a canonical SHA-256 definition checksum. It serializes publication across actors. Rows are immutable, effective intervals are [this start, next start), and duplicate version/key conflicts fail rather than changing history. Exact same-key publication replay returns its original 201 payload. Reusing a key for a changed definition returns 409. Publication keys belong to policy rows; the earlier idempotency_requests resource FK remains specific to loans.

An authorized policy:simulate Risk Analyst posts a candidate definition and hypothetical DecisionFacts to /policies/simulate. The result is labeled SIMULATION/HYPOTHETICAL_OPERATOR_INPUT and persists no loan/decision. Administrators do not gain simulation/evaluation authority through policy:manage. An assigned analyst can also replay an existing decision using its frozen policy/facts through /decisions/{id}/replay; it returns matches_original and never rewrites the result. Unsupported historical algorithm versions fail explicitly rather than silently using a newer algorithm.

There is no policy editor/simulator page in this release. Authenticated API requests use the cookie/CSRF procedure in the authentication guide and the [API inventory](../api/endpoints.md). Local API documentation lists the routes and request fields; GET /policies returns stored definitions, and this guide describes result behavior. API publication/simulation are the implemented administration surface.

## Scoped recovery

Role membership alone does not authorize access to another applicant's processing. Configure an existing active verified Risk Analyst with decision:evaluate, using the prior audited account-management flow. The following project-owner maintenance command assigns only the specified application; substitute actual synthetic UUIDs and the intended environment:

```powershell
Push-Location './backend'
try {
    & './.venv/Scripts/python.exe' -m app.db.decision_assignment `
        --environment development --application-id '<application UUID>' --evaluator-id '<analyst UUID>'
} finally { Pop-Location }
```

The helper verifies the exact loopback database/owner and existing evaluator role/permission. It accepts only stranded/failed processing, refuses a live claim, grants no role/permission and commits a redacted assignment audit. Replacing a different assignee requires explicit --replace. It does not create a staff work queue or final-resolution capability.

The assigned analyst reads /decisions/{id}/evidence for current application revision, execution checkpoints, lease, provider attempts and private trace. Recover with POST /decisions/{id}/evaluate, empty JSON, bound CSRF/Origin, quoted If-Match revision and a **new** Idempotency-Key. Only SUBMITTED, PROCESSING_ERROR or an expired execution can recover; terminal outcomes cannot be reopened. An unexpired concurrent execution returns 409. The old failed key always retains its original 503.

An expired execution is marked failed before a new fenced claim begins. Recovery uses the pinned policy; legacy submissions pin their first recovery execution without rewriting the earlier submission snapshot. Provider facts and KYC validity are checked again. A late old provider cannot update the new decision. A process crash may leave a checkpoint until explicit assigned recovery; there is no automatic worker or polling guarantee.

## Persistence and source files

| File | Purpose |
| --- | --- |
| backend/app/services/decision_engine.py | Typed bounded policy predicates, exact DTI/risk, guards, fraud indicator scoring, checksum, trace and reproducible snapshots. |
| backend/app/services/decisions.py | Ownership/assignment, claims/checkpoints, provider attempts, evidence pinning, technical failure and immutable public outcome. |
| backend/app/api/decisions.py | Assessment submission, assigned evidence/recovery/replay and policy list/publish/simulate APIs. |
| backend/app/models/decisions.py | Policy, execution, decision, assignment and provider-attempt persistence constraints. |
| backend/migrations/versions/0005_decision_engine_versioned_policies_and_fenced_decisions.py | Additive five-table migration, grants and immutable-result triggers. |
| backend/migrations/versions/0006_policy_publication_keys.py | Add author-scoped durable policy publication keys without changing the applied prior migration. |
| backend/app/db/seed.py | Idempotent reviewed policy/reference seeds without accounts. |
| backend/app/db/decision_assignment.py | Explicit guarded recovery assignment and audit. |
| backend/app/db/verify_cycle.py | Refuse opt-in reset when decision records or non-seed policies remain. |
| frontend/src/services/loans.ts, pages/LoanPages.tsx | New assessment submission, confirmed-error handling, fresh detail reads, public outcome and assessed-value display. |
| backend/tests/test_decision_engine.py | Decision tables, exact boundaries, policy safety, operator/risk/fraud and replay checks. |
| backend/tests/test_decision_api.py, test_decision_concurrency.py | Real PostgreSQL/HTTP integration and committed concurrent claim/recovery fences. |
| qa/tests/auth/test_decisions.py | Independent live HTTP expectations, SQL persistence/grants and runtime publication behavior without backend imports. |
| qa/tests/frontend/test_decision_pages.py | Real UI approval, rejection, technical failure and reload evidence. |
| scripts/verify-phase8.ps1 | Full current build/static/migration/SQL/HTTP/browser gate. |

Snapshots retain product, policy, algorithm, exact input facts, provenance, rule/guard traces and evaluation time. Sanitized attempts retain kind, code, status, duration and correlation. Runtime roles cannot mutate policy/decision/attempt rows or write assignments, and cannot delete executions. Completed execution UPDATE is blocked. Maintenance/test cleanup is confined to guarded generated fixtures; unrelated records/counters are preserved.

No real financial providers, device collection, general malware assurance, manual-resolution override, staff queue, notification delivery, payment, workflow/graph/ML, circuit breaker, asynchronous callback, production load/security guarantee or full requirement acceptance is claimed. See the verification record for observed tests and the RTM for remaining acceptance work. Phase 9 is manual testing and recorded exploratory/defect evidence.
