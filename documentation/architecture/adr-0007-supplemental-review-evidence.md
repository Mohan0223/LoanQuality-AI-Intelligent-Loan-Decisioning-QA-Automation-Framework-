# ADR 0007: Supplemental review evidence preserves the original assessment

Date: 24 December 2026. Status: **DOMAIN PREFLIGHT VERIFIED; STORAGE/PROVIDER/HTTP/UI INTEGRATION PENDING**.

## Decision

Treat requested additional documents as supplemental review evidence, stored separately from original KYC documents and automatic decision evidence. Migration0009 already delivers explicit requests; it does not authorize uploads. Reopening the ordinary KYC upload path during MANUAL_REVIEW would change the assessed revision and violate the existing approval guard. Supplemental acceptance must therefore record a separate fact without updating the assessed KYC revision or loan outcome. An originally incomplete, changed, expired or purged KYC assessment still requires a separately designed refresh/reassessment path before approval.

The new [pure preflight module](../../backend/app/services/review_fulfillment_domain.py) separates applicant upload commands, server-loaded case/document facts, completed verification proofs and staff acceptance commands. It performs no I/O and is not connected to runtime operations. [Verification](../testing/core-fulfillment-domain-verification.md) covers its rules and the existing guards. Models must be constructed through validation; unchecked model copies are not validation.

```mermaid
flowchart LR
    A[Published open request] --> B[Owner submits one validated synthetic document]
    B --> C[Fresh leased verification of exact content]
    C --> D[Current assigned staff explicitly accepts evidence]
    D --> E[Immutable supplemental acceptance]
    E --> F[Separate final resolution with original KYC and override checks]
```

This is the intended integration flow. Only request publishing/delivery and the new pure preflight contracts are implemented at this step.

## Upload contract

The command supplies only application/request references and expected application revision. The adapter supplies live identity, original decision/policy/KYC revision, immutable request source bindings, current request state and document facts. Upload requires an active verified Applicant who owns the case, `loan:read_own` and `kyc:manage_own`, an unresolved original MANUAL_REVIEW decision, matching revision and an OPEN request. Cross-owner/missing targets must be masked by the eventual HTTP adapter before any document processing.

Only the requested synthetic category and the server-pinned synthetic subject are allowed. The pinned subject must come from assessed evidence when present; a missing baseline needs an explicit server-derived synthetic subject, never client authority. The existing exact-template validator must check the actual bounded bytes, application/category/subject/expiry, safe filename, format and MIME before constructing a document descriptor. A descriptor is not proof that arbitrary client bytes were validated. Declared hashes, byte counts, validity or success flags must never be accepted as authoritative HTTP fields.

One immutable document snapshot is allowed per request. Replacement needs a new private event and explicitly published request. Server-loaded application-wide remaining slots and the configured file limit also apply, counting original and supplemental stored documents together. The preflight permits a positive configured file limit up to the existing10MiB ceiling; it does not increase the current5MiB default. The submitted document must be unexpired. The plan retains original decision/policy/assessed-KYC references and advances the application revision once; it neither creates a KYC version nor marks the evidence verified.

## Fresh verification and acceptance

Verification needs a new durable operation for the exact submission. The future adapter must authenticate its initiator, commit a unique active claim/nonce and lease, release database locks before provider work, then reload live authority and case/request/document state under coordinated locks. Finalization must compare the current claim ID and application revision, reject a late/superseded/expired claim and atomically store a completed result with the next revision. A cached original KYC result is not supplemental verification. Completed results and their source references must be immutable. Technical failures are SERVICE_UNAVAILABLE, with no verified-validity window or business outcome; retry must explicitly create a new fenced operation against the same immutable submission.

The domain accepts only a completed proof. It binds application, request, submission, original decision/policy, category, subject, exact content hash and latest claim ID. A claim lease must be positive and at most five elapsed minutes, bounded by request/document validity, and completion must occur strictly before lease expiry. Claim and completion each advance an application revision; the completed revision is exactly the claim revision plus one and cannot be ahead of the current case. Claim revision must follow upload. Provider work must start after submission and finish no later than acceptance. This proof shape does not itself implement storage fencing or prove a provider call occurred.

Only VERIFIED results are usable for acceptance. Their validity is positive, at most24 elapsed hours from completion, and bounded by both the request expiry and document validity. The24-hour ceiling limits reuse of supplemental verification; it is not a production lending policy. Times normalize to UTC so repeated local-clock hours cannot extend leases or validity. Acceptance may occur after the operation's lease ends if it completed before lease expiry and its verification remains valid. A new unrelated comment revision does not invalidate immutable evidence, but acceptance still requires the latest application ETag and current assignment.

Acceptance is a separate explicit action by active verified assigned Officer/Analyst staff with both assigned-read and comment capabilities. Self-acceptance is denied. Staff provide the exact submission/verification references, current application revision and a private trimmed10–1000 character reason. Purged content, duplicate acceptance, stale/failed/foreign/superseded proof, expiry/cancellation or a closed review blocks acceptance. The resulting immutable acceptance retains original assessment references, submitted document/proof/claim, accepting actor/time and one revision increment. It records no loan outcome and grants no override authority. Final resolution remains a separate action under the existing scoped override and original KYC checks.

## Pending persistence and public contract

Proposed resources below are not installed and have no migration or runtime privilege at this step:

| Proposed resource | Required persistence behavior |
| --- | --- |
| `review_evidence_submissions` | One request-bound immutable document snapshot, encrypted content, validated metadata, original assessment pins and upload revision; finite retention under the application lock. Owner/staff download projections need explicit authorization and safe names. |
| `review_evidence_verifications` | Fenced active claims with finite lease and attempts; immutable completed outcome/source references; no raw provider bodies in public output. Explicit bounded retry after technical failure/expired claim. |
| `review_evidence_acceptances` | Unique request/submission acceptance, immutable reason/actor/time/proof and original assessment references; runtime SELECT/INSERT only. |

All request, submission, verification, acceptance, cancellation, resolution, reassignment, withdrawal and retention mutations must coordinate on the same application lock after live account locks. Success must atomically persist revision/audit/intent, with full rollback on failure. Audit uses fixed codes/IDs rather than private text, content, subject or raw provider data. No external mail/provider or worker infrastructure is introduced by this decision.

Before activating acceptance, cancellation must recognize accepted submissions and reject cancelling an already accepted request. Owner reads should project request lifecycle and supplemental progress separately, without exposing private acceptance reasons, staff/claim IDs, content hashes or subject references. Existing request status meanings and historical responses must be preserved. Uncertain writes require a fresh read before another action. Completed operations need scoped idempotency/replay semantics that recheck current read authority; do not reuse historical loan-submission keys for supplemental documents.

The next increment must implement and verify storage, live HTTP authorization, streaming/file bounds, durable claim finalization/recovery, database constraints/privileges/rollback/races and protected retention. Request UI follows those adapters. Supporting-evidence acceptance is not an automatic or mandatory new approval path; existing final-resolution behavior remains unchanged until a separately reviewed policy says otherwise. Hosted/human acceptance and substantial graph implementation remain outside this domain step.
