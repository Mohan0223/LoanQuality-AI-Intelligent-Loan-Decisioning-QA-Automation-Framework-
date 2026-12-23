# ADR 0002: staged application submission before assessment modules

Date: **4 December 2026, Asia/Calcutta**. Status: implementation decision for the authorized Phase 5 delivery. This defines an interim boundary; it does not accept unfinished calculation, KYC or decisioning requirements.

## Context

Phase 5 adds loan products, applicant profiles, application forms/APIs, history, state transitions and validation. Financial calculations are Phase 6, document upload/mock KYC Phase 7, and automatic risk/decision execution Phase 8. The Phase 0 proposal describes a final synchronous submission/evaluation request. Those dependencies do not exist in Phase 5 and must not be replaced with invented estimates, verified evidence or decisions.

## Decision

Phase 5 provides an owned application record through `DRAFT -> SUBMITTED -> WITHDRAWN`, and permits `DRAFT -> WITHDRAWN`. Submission validates the required declared data and current published product, freezes applicant/product/financial inputs, records terms acceptance, history and redacted audit facts, and commits a durable idempotency result atomically. It returns **200 with status SUBMITTED and assessment_available=false**. This means the application was recorded; it is not an approval, offer or claim that processing has started.

The interface says assessment is unavailable in this release. No background worker, evaluation timer or 202 response is implied. The synthetic KYC step records a reference only. It does not upload a file or change a verification status. The published rate is shown from the catalog; EMI and eligibility are left to the later verified modules.

All protected operations recheck the live account and current permissions. Only an Applicant with the appropriate own-resource permission can manage these applications. Administrator/QA/staff roles do not gain access to applicant facts through their role name. Published product reads retain their separate permission.

Mutable profile/application requests require the quoted revision from the current response in `If-Match`. Stale writes conflict. Creation and submission require an actor/scoped `Idempotency-Key`; exact authorized retries return the original saved payload/revision without repeating state, history or audit effects. Reusing a key for changed input conflicts. An original response can be older than the current record after withdrawal; a fresh GET returns the latest state. Idempotency records are retained rather than expiring into unsafe resubmission.

Submitted detail uses frozen inputs. Later profile edits or product lifecycle changes must not rewrite the recorded submission. Declared credit scores and finances are unverified inputs, and a zero income is valid data rather than an automatic decision. Published product configuration remains protected by the existing database trigger; Phase 5 uses the seeded catalog rather than exposing an unfinished administration editor.

## Consequences and later integration

Phase 5 can verify persistence, ownership, data validation, concurrency, idempotency and state history independently. FR-LOAN-001's calculated preview and FR-LOAN-004's decision execution remain partial until their later dependencies pass. All other model states remain reserved for their actual services; no Phase 5 endpoint can forge APPROVED, REJECTED, KYC or risk outcomes.

Phase 8 will compose the synchronous evaluator after the committed submission checkpoint, with the planned execution/lease/fencing safeguards. Previously recorded SUBMITTED applications will require explicit controlled recovery. Replaying a Phase 5 idempotency key must retain its original result and must not silently start a new decisioning side effect. This integration needs its own tests and documentation before enabling it.

Application notification delivery, full product administration, assessment explanations and summaries remain scoped to their later modules. Existing schema and accepted migrations are preserved; new persistence changes use a reviewed migration. This decision does not authorize production lending or replace the remaining project acceptance gates.

Phase 8 implementation note (16 December 2026): [ADR 0005](adr-0005-versioned-synthetic-decisions.md) implements a new submit-assessment path and makes it the portal default. The earlier record-only endpoint and all original replays retain this ADR's contract. Explicit assigned recovery handles historical SUBMITTED applications; no GET/replay starts new assessment.
