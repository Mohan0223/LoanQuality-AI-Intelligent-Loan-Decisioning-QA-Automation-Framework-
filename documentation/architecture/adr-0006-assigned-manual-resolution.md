# ADR 0006: Assigned manual resolution preserves automated evidence

Date:23 December2026; updated24 December2026. Status: **review/request persistence, fourteen HTTP operations, private events, explicit public request delivery and core review/admin UI implemented locally; controlled fulfillment/request UI pending**.

## Context

FR-REV-001/002 require assigned review and explicit override authority. At the design baseline an assessment could reach MANUAL_REVIEW, but no staff resolution API existed. `loan_decisions` is unique per application, immutable and linked to one completed execution. Updating it would destroy historical evidence. Existing `decision_assignments` authorize interrupted-assessment recovery, not manual review. Core review precedes graph infrastructure.

## Implemented domain contract

[The pure domain module](../../backend/app/services/manual_review.py) separates strict request commands from server-loaded identity, assignment, grant and evidence facts. The command contains application, original decision, pinned policy, expected revision, APPROVED/REJECTED outcome and a trimmed 10–1000 character internal reason. Extra fields, type coercion and control/format characters are rejected.

Resolution requires an active verified Officer or Analyst, assigned-read permission and an exact current assignment. Self-review is denied. Administrator base role supplies no underwriting authority. A separate unrevoked application/reviewer-scoped override grant must be valid on `[starts_at, expires_at)` and issued by another administrator. The future grant service must verify the grantor's live capability: the domain model cannot prove who issued a stored grant.

Application and original decision must both still be MANUAL_REVIEW, with no previous resolution. Application, decision, policy and revision must match exactly. Approval also requires current VERIFIED KYC, the assessed revision and a strictly future expiry. Missing/changed/expired evidence blocks approval; a reasoned rejection can close the review without claiming verified KYC. A changed KYC revision needs a separately defined refresh/reassessment path before approval. PROCESSING_ERROR and automatically terminal decisions are ineligible here.

The immutable output is a proposed resolution retaining original references, reviewer/grant, time, internal reason, terminal status, public code MANUAL_APPROVAL/MANUAL_REJECTION and the next application revision. It performs no I/O and grants no write authority. Construct models through validation; unchecked copies are not validation. Hiding notes from `repr` does not redact serialization. Public output must explicitly allowlist fields.

## Persistence and atomicity

Migration `0007_manual_review` implements the first three resources below and extends the existing encrypted notification outbox with REVIEW_OUTCOME. The subsequent0008 migration implements private review events and their GET/POST APIs.

| Resource | Contract |
| --- | --- |
| `review_assignments` | One current reviewer per application, separate from recovery assignments; audited replacement. |
| `review_override_grants` | Reviewer/application scope, administrator and validity/revocation; immediate grants last 1–24 hours; no seeded standing grant. Reissue revokes prior grants, reassignment revokes prior application grants, and stored grant fields permit only one-way revocation. |
| `review_resolutions` | Append-only, unique application/original decision; pinned policy, reviewer/grant, internal reason, public code/time. Preserve automatic decision and completed execution unchanged. |
| `review_events` | Migration0008: immutable assigned comments, internal evidence requests and nonbinding recommendations; action-specific permissions, private text, original references and unique next revision. Recording an event alone sends nothing. |
| `review_evidence_requests` | Migration0009: explicit separate public instruction, source-derived category, unique event/application/category binding, bounded expiry and first cancellation only. Ordinary runtime receives SELECT/INSERT and UPDATE only on cancellation columns; no DELETE. |
| History/audit | One guarded application revision/status update and one history/audit event in the resolution transaction. Audit includes fixed codes/IDs, never free-text notes or provider bodies. |
| Notification intent | Deduplicated encrypted REVIEW_OUTCOME intent in the same transaction. The local file-mail dispatcher validates a closed payload containing only public outcome/reference fields and expiry, retains bounded retries and clears delivered ciphertext. No external mail service is used. |

[The service](../../backend/app/services/reviews.py) reloads live accounts/session/roles and permissions. Administrative assignment/grant creation uses the existing sorted administrator/target account locks; resolution locks its reviewer account; revocation locks its administrator account. All then acquire the same application lock before changing review authority or resolving. Existing withdrawal, KYC upload/verification and content retention also take the application lock before changing application/evidence facts. The KYC case is locked next. Immutable automatic decisions and document metadata are read under that application lock; document `FOR UPDATE` is unnecessary and would require extra runtime privilege. No document privilege was added.

After lock acquisition the service uses PostgreSQL `clock_timestamp()`, reruns the domain guard, inserts a uniquely constrained resolution, compare-and-sets the application revision and appends history/audit/intent. The service never commits or delivers mail. Callers must commit success and roll back errors. An injected audit failure was verified to roll back all effects. Local delivery occurs only after commit; delivery failure leaves the resolution intact with a pending retry. Database-owner test cleanup may delete fixture evidence; ordinary runtime roles cannot update/delete resolution evidence or alter grant scope/expiry.

The subsequent HTTP adapter now uses the existing bound-session and CSRF/Origin dependencies, commits successful operations, rolls back failed operations and records fixed-code authorization denials. It dispatches queued local mail only after commit. The transactional service remains independent of HTTP and does not itself commit or deliver.

Independent committed-session tests now cover one-winner resolution, grant revocation, reviewer reassignment, applicant withdrawal, grant expiry during an observed PostgreSQL lock wait and successful resolution through the real restricted runtime login. This is bounded concurrency evidence, not long-running stress or every possible interleaving.

## API and visibility

Review reads, administrative assignment/grant operations, resolution and event GET/POST are registered:

- `GET /api/v1/reviews`: bounded assigned-only queue.
- `GET /api/v1/reviews/{application_id}`: assigned facts and the staff resolution, if present; paginated event history uses its own route.
- `GET /api/v1/reviews/{application_id}/events`: bounded current-assignee-only private history.
- `POST /api/v1/reviews/{application_id}/events`: revision-bound private comment, internal evidence request or nonbinding recommendation under its specific capability.
- `POST /api/v1/reviews/{application_id}/resolve`: quoted `If-Match`, decision/policy reference, outcome and reason. Actor, grant, time and application ID come from the server-bound context/path; body spoofing is rejected.

This single-use resolution conflicts on stale/duplicate/concurrent attempts; uncertain clients first read current state. Do not reuse submission idempotency resources or replay after authorization revocation. Implemented mappings: 404 for unassigned/missing targets, 403 for missing override authority after assignment checks, 409 for stale/closed/changed evidence, 422 for malformed commands and existing 401 for unauthenticated requests. Adapters must mask target existence before returning domain codes.

Applicant detail/list/decision reads now compose original automatic evidence with an optional explicitly allowlisted public resolution projection. Internal reason, grant/assignment and fraud details stay staff-only. Existing completed submission/recovery responses remain historical snapshots. Synthetic approval is not a credit offer or disbursement.

## Verification and next steps

The subsequent [ADR0007](adr-0007-supplemental-review-evidence.md) defines supplemental upload/fresh-proof/acceptance preflight without changing original assessed KYC. Its [183 new cases and327-case scoped run](../testing/core-fulfillment-domain-verification.md) are verified locally; runtime fulfillment adapters remain pending.

Migration0009 now connects the request domain through [the transactional adapter](../../backend/app/services/review_evidence.py) and [four HTTP operations](../../backend/app/api/review_evidence.py). It uses live user/application locks, database wall-clock time, fresh revisions, scoped source/request lookup, atomic redacted audit and encrypted local intent, followed by postcommit delivery. Owners get a paginated public allowlist; staff need current assignment. Pending cancellation clears ciphertext, while leased/delivered mail cannot be recalled. Final request state remains authoritative. [Delivery verification](../testing/core-evidence-delivery-verification.md) records772 backend,63 independent HTTP,32 SQL and25 framework passes. Both databases have clean drift checks and empty fixture state. Upload/fresh-verification acceptance and request UI remain pending, with the original assessed-KYC revision guard unchanged.

The next evidence-request increment now has a [pure domain contract](../../backend/app/services/review_evidence_domain.py) and [scoped verification](../testing/core-evidence-domain-verification.md):95 request cases and49 existing resolution cases passed. Assigned active verified staff need both assigned-read and comment capabilities, but requesting evidence grants no override authority. Publication derives the category from an unpublished EVIDENCE_REQUEST event of the same application/original decision/policy, requires a fresh revision and separately supplied public text, and advances the revision once. Validity is1–168 hours (default72). Private event text is absent from the contract; no automatic copying occurs.

Effective status is CANCELLED first, then CLOSED when the application leaves MANUAL_REVIEW, then EXPIRED at or after expiry, otherwise OPEN. First cancellation requires an open request and advances once; a repeated cancellation with current review authority/revision preserves the original actor/time and makes no change. Stale repeats conflict. A cancelled or expired event cannot be republished; a new request needs a new source event. The public projection includes only request ID, category, public instruction, status and creation/expiry/cancellation times. The initial domain-only step did not implement adapters; the migration0009 delivery step above now verifies owner-scoped reads, existence masking, locked reloads, database uniqueness/immutability, transactional audit and postcommit encrypted local delivery. Upload/fresh-verification acceptance remains separate; the existing assessed-KYC revision approval guard is unchanged.

[49 domain cases](../testing/core-review-domain-verification.md) exercise roles, assignment, self-review, grant scope/revocation/expiry, references, stale/terminal states, KYC and strict private errors. See [persistence verification](../testing/core-review-persistence-verification.md) for migration and transaction results.

Fourteen review/request HTTP operations now cover queue/detail, configuration metadata, assignment/grants, resolution, private events and explicit public requests; see the [API inventory](../api/endpoints.md). No standing authority is provisioned. Earlier HTTP/event/UI results remain scoped historical records. The [core reviewer/applicant screens](../frontend/phase-14-assigned-reviews.md) and [administrative configuration UI](../testing/core-review-administration-verification.md) are locally browser-verified. Next: controlled evidence upload/fresh-verification acceptance, request UI and hosted verification. Submission and automatic-outcome intents, audit visibility, release/recovery and human acceptance remain open. Neo4j stays deferred.
