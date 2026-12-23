# ADR 0005: versioned synthetic assessment and explicit historical compatibility

Date: **16 December 2026, Asia/Calcutta**. Status: Phase 8 implementation decision. This extends [ADR 0002](adr-0002-phased-loan-submission.md), [ADR 0003](adr-0003-versioned-financial-calculations.md) and [ADR 0004](adr-0004-controlled-synthetic-kyc.md).

## Submission boundary

The portal submits new applications through **POST /api/v1/loans/{id}/submit-assessment**. It validates and records the immutable submission, pins a policy, creates a durable execution and invokes synchronous bounded mock assessment in that request. A completed automatic business outcome returns 200; a recorded technical failure returns 503 with PROCESSING_ERROR and no business decision. There is no 202/background-worker promise.

The earlier **POST /api/v1/loans/{id}/submit** remains an explicit record-only compatibility contract. Its old payload/revision and durable keys must retain their original behavior. A replay must never acquire a new assessment side effect. Already recorded SUBMITTED applications require explicitly assigned recovery. The new submission uses an independent execution ledger and an internal hashed record-only submission key, so client key reuse cannot collide with the old endpoint's saved response. This endpoint split replaces the earlier proposal to change the old submission response in place.

## Authority and policy safety

The evaluator consumes frozen product/principal/tenure and frozen declared existing monthly debt. Credit score, income and fraud facts come only from the controlled mock-provider adapters. Declared credit score and declared income remain visible as declarations and never substitute for those mock facts. Existing debt is explicitly labeled **FROZEN_APPLICANT_DECLARATION**; it is not claimed to be provider-verified. This remains a synthetic educational assessment.

DEMO-DEC-1 compares projected DTI using exact rational arithmetic over decimal strings, independently of the ambient Decimal context or rounded display. Initial DEMO-POLICY version 1 applies the planned order: provider availability, zero/missing required data, KYC, fraud, score below 600, DTI above 50%, score at least 750 with DTI at most 35%, then manual review. Equality boundaries are inclusive as documented. Technical failure is distinct from a business rejection.

Policies are typed closed-field/operator trees, not source code. Rules, priorities, fallback, operands, tree depth, node count and total JSON size are bounded and validated. Mandatory data/KYC/fraud guards execute before configurable business rules. The trace records each configurable predicate and each mandatory guard, including later matches that did not select the outcome. No eval, dynamic source or executable expression is accepted. Approval-bearing publication additionally requires compatible ordered credit/DTI rejection guards: a score floor of at least 600 and a DTI cap of at most 50%. Hypothetical simulation can explore relaxed candidates without publishing them.

Published policy rows are immutable. They identify code/version, canonical SHA-256 definition checksum, effective start, authenticated author and author-scoped publication key. Publication serializes across actors and accepts only the next version. Effective intervals are implicit **[this start, next published start)**; an older row need not be rewritten to close its interval. Execution snapshots pin the actual policy definition and identifier, so later publication cannot change historical evaluation or replay. The initial seed is deterministic and refuses a changed checksum rather than overwriting history.

Candidate simulation is explicitly hypothetical and cannot persist a live decision. Historical replay uses saved facts and policy, checks algorithm compatibility and compares the reproduced result without rewriting the original. Publication and simulation have separate permissions. Administrator configuration authority does not grant direct application evaluation or manual override.

## Claims, checkpoints and evidence

New tables retain policies, execution claims, immutable automatic decisions, scoped recovery assignments and append-only sanitized provider attempts. A partial unique index permits at most one RUNNING execution per application, and one automatic outcome can exist for the application. A later manual-resolution module needs an additive supersession design; it must not rewrite this automatic result.

Short transactions use actor then application locks. VALIDATING, KYC_PENDING, RISK_ASSESSMENT, FRAUD_CHECK and DECISION_PENDING checkpoints commit before external provider work. Each provider uses stable execution/kind idempotency and bounded transport retries. Provider waits hold no actor/application transaction locks. Attempts carry coded outcomes, HTTP status, duration and request correlation without raw response bodies or secrets.

Finalization rechecks live authorization/assignment, claim token/lease, application state, KYC revision/evidence and expiry. Completed executions and their original response/status/revision become immutable. A late old provider cannot publish after explicit recovery has failed its old claim. A crash leaves the last committed checkpoint and an expiring claim; no worker is invented to complete it. Storage failure returns a sanitized error, and an uncommitted transition/audit is not claimed to exist.

Technical failure creates no loan_decisions row. An assigned active Risk Analyst with decision:evaluate can explicitly recover a stranded SUBMITTED or PROCESSING_ERROR application, or an expired claim. Role membership alone supplies no application scope. A guarded owner maintenance command configures the assignment after verifying the exact project database, active verified evaluator, existing role/permission, permitted application state and absence of a live claim. It changes no role or permission and audits the assignment. It creates no manual-review task or override authority.

The applicant sees only its authorized public outcome, reasons, policy/algorithm references and educational notice. Internal fraud indicators, provider facts and full traces are restricted to the assigned evaluator. Previously frozen applicant/product/financial snapshots and original submission replays remain preserved.

## Fraud indicators and remaining scope

DEMO-FRAUD-1 takes the maximum controlled signal: LOW/0 without indicators, MEDIUM/50 for shared synthetic contact/device or inconsistent facts, HIGH/80 for duplicate synthetic identity. Unknown evidence stays UNKNOWN. It retains all sorted indicator codes. Shared contacts are legitimate in real life and these synthetic indicators establish no real-world fraud conclusion. The current application does not collect device fingerprints; device indicators are operator-controlled mock facts.

The current catalog's score floor is 600; a product with another floor fails closed until explicit product/policy compatibility mapping is supplied. Manual-review assignment/resolution, staff work queues, product/policy administration pages, outcome notifications, real credit providers, payment processing, asynchronous callbacks, circuit breakers and operational-scale recovery remain separate work. Exact implementation and execution evidence belong in the Phase 8 guide and verification record; this ADR alone is not test evidence.
