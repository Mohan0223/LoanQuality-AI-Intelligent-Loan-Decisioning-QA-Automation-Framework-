# Phase 0: domain, data, and API design

> **Historical planning baseline, 29 November 2026.** The user instructed continuation into Phase 1, whose local foundation was verified on 30 November. Statements/checklists below describe the original planning stage. Consult [current project state](../../PROJECT_STATE.md) and [scoped execution evidence](../testing/phase-1-verification.md) for implemented versus pending work; current implementation/verification progress is tracked in the RTM, without treating partial evidence as full acceptance.

Status: **PLANNED / DRAFT FOR REVIEW**, 29 November 2026 (Asia/Calcutta). No endpoint, table, calculation, migration, or test described here exists yet. The rules below are educational examples, not real lender policies. Requirements are identified in [01-requirements.md](01-requirements.md); architecture is in [05-architecture.md](05-architecture.md).

## 1. Financial and input contract

The initial demonstration uses INR. JSON amounts/rates are decimal strings; Python creates `Decimal` from those strings, never through a float. Money is persisted as PostgreSQL `NUMERIC(18,2)`, annual percentage rates as `NUMERIC(8,4)`, and ratios for reporting as `NUMERIC(38,12)` so small positive income does not overflow a narrow ratio column. Reject values outside their storage bounds and excess input precision rather than silently truncating them. Calculations use a local Decimal context with 34 significant digits and `ROUND_HALF_UP`; display currency is quantized to `0.01`. Threshold comparisons use the unrounded ratio, not its displayed percentage; for positive income, compare equivalent Decimal cross-products such as `100*(debt+EMI) <= 35*income` to avoid ratio-division rounding at the boundary. Record the rounding/calculation algorithm version with the assessment snapshot. These are proposed implementation choices requiring review.

Let principal be `P`, annual percentage rate `a`, monthly rate `r = a / 1200`, and positive integer tenure `n` in months. For `r > 0`, `EMI = P*r*(1+r)^n / ((1+r)^n-1)`. For `r = 0`, `EMI = P/n`. The authoritative proposed monthly obligation is the two-decimal contractual EMI; calculate projected DTI from this obligation, preserving ratio precision. Existing DTI is `100*existing_debt/income`; projected DTI is `100*(existing_debt + EMI)/income`. No division occurs when income is zero; store the ratio as NULL with a reason, rather than infinity, zero, or an invented credit score.

Core summaries show the rounded regular EMI, estimated repayment/interest, disposable monthly income `income-debt-expenses-EMI`, and annual loan-to-income `P/(12*income)` when income is positive. At zero interest, total repayment is exactly `P` and interest is always `0.00`; pay the rounded `P/n` regular installment for the first `n-1` months and adjust the final installment to `P-(n-1)*EMI`. Rounding residue is principal adjustment, never interest. At positive rates, estimate total repayment by rounding `n*unrounded_EMI` to two decimals and estimate interest as that total minus `P`; explain that installment rounding may require a final adjustment. Advanced FR-FIN-004 adds the full decimal amortization schedule, remaining principal after a stated installment, configured fee/timing conventions, and effective-cost calculations; reconcile final-installment rounding and disclose every assumption. Do not describe an unsupported cost estimate as a regulatory APR.

Independently checkable fixture: `P="120000.00"`, `a="0.0000"`, `n=12`, income `"100000.00"`, debt `"10000.00"` gives EMI `"10000.00"`, existing DTI `10%`, projected DTI `20%`, and estimated repayment `"120000.00"`. Changing debt to `"25000.00"` gives exactly 35%; debt `"40000.00"` gives exactly 50%. These are expected examples, not executed test results. A zero-rate synthetic product fixture must explicitly permit these values.

Age is derived on the backend from date of birth and the recorded submission date using a documented birthday rule; future dates are invalid. Educational limits are inclusive age 18–75, score 300–900, amount INR 10,000–5,000,000 and tenure 6–360, intersected with product limits. Finances are nonnegative; tenure is integral. Required strings have bounded lengths, validated enums and no blank-only values. Applicants can enter declared synthetic score/income, but the authoritative verified assessment comes from the controlled mock provider; applicants cannot select provider outcomes.

## 2. Business rules and decision precedence

Every rule is PLANNED. Published policy `DEMO-POLICY`, initial version 1, stores rule IDs, priority, typed conditions, reasons, effective interval, author and checksum. The following decisions use verified provider facts and pinned product configuration. State/technical status and business outcome are separate fields.

| Rule | Priority / contract | Behavior and boundary |
| --- | --- | --- |
| BR-001 | Input validity before processing | Missing required submission fields, invalid precision/types, outside product/global ranges, inactive product or missing consent produce 422/400 with no submission/decision. Unexpected missing required facts discovered after submission are recorded for manual review with MISSING_REQUIRED_DATA. |
| BR-002 | Required provider availability | Timeout, unavailability, authentication error or malformed required provider data prevents an outcome. Bounded eligible retry then PROCESSING_ERROR, TECHNICAL_PROCESSING_ERROR or CREDIT_DATA_UNAVAILABLE, and 503; no approval/rejection row is created. Recovery is explicit. |
| BR-003 | 1: calculable required evidence | Zero verified income produces MANUAL_REVIEW / ZERO_INCOME_REVIEW and NULL DTI; missing/unverifiable required facts produce MANUAL_REVIEW / MISSING_REQUIRED_DATA after technical availability has been distinguished. |
| BR-004 | 2: KYC | VERIFIED is required to proceed to an automatic approval/rejection. NOT_SUBMITTED, PENDING, FAILED, EXPIRED or MANUAL_REVIEW produce MANUAL_REVIEW / KYC_INCOMPLETE. SERVICE_UNAVAILABLE follows BR-002. Failed verification is not proof of fraud. |
| BR-005 | 3: fraud indicators | MEDIUM/HIGH or UNKNOWN fraud evidence produces MANUAL_REVIEW / FRAUD_REVIEW_REQUIRED. A shared contact/device is an indicator needing review, never proof of fraud. Required but unavailable evidence follows BR-002. |
| BR-006 | 4: low verified credit | Verified score <600 produces REJECTED / CREDIT_SCORE_BELOW_LIMIT. Exactly 600 does not match. All earlier mandatory-data/KYC/fraud guards must have passed. |
| BR-007 | 5: high verified projected DTI | Projected DTI >50% produces REJECTED / PROJECTED_DTI_ABOVE_LIMIT. Exactly 50% does not match. Use unrounded ratio comparison. |
| BR-008 | 6: low-risk approval | Score >=750 AND projected DTI <=35% AND KYC VERIFIED AND fraud LOW produces APPROVED / APPROVED_LOW_RISK. Exactly 750 and 35% qualify if all other guards pass. |
| BR-009 | 7: eligible default | Remaining valid cases produce MANUAL_REVIEW / MEDIUM_RISK_REVIEW; UNKNOWN risk never silently becomes LOW. |
| BR-010 | Risk classification | Score 750–900 LOW, 600–749 MEDIUM, 300–599 HIGH. Projected DTI <=35% LOW, >35% and <=50% MEDIUM, >50% HIGH. Combined risk is the more severe category; required missing/undefined evidence gives UNKNOWN. Overall classification alone cannot bypass BR-003..009 precedence. |
| BR-011 | Deterministic fraud baseline | Proposed mock scoring: no indicators score 0/LOW; shared contact/device or inconsistent synthetic facts score 50/MEDIUM; duplicate synthetic identity score 80/HIGH; use maximum triggered score and retain all codes. No usable evidence gives NULL/UNKNOWN. No real device fingerprint or bank credential is collected. |
| BR-012 | Structured rule safety | Only typed allowlisted fields/operators (`eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `in`, `not_in`, null checks, AND/OR/NOT) are allowed; no eval, Python source or arbitrary expressions. Publish rejects duplicate priorities, ambiguous policy intervals, invalid operands, missing terminal fallback or unsupported actions. |
| BR-013 | Reproducibility | Freeze input/provider assessment references, product/policy versions, algorithm versions, effective evaluation time and all rule traces. Evaluate predicate truth for the trace, record matched IDs, and select the first applicable decision rule. Do not treat a later matched rule as permission to override an earlier guard. |
| BR-014 | Manual resolution | Only an assigned active Officer/Analyst with explicit scoped decision:override grant can resolve an initial MANUAL_REVIEW decision; require reason, prior decision ID, expected revision and idempotency key. Append a superseding APPROVED/REJECTED decision; do not mutate the original decision. Administrator base role supplies no underwriting permission. |
| BR-015 | Withdrawal | Owner can withdraw DRAFT, SUBMITTED or MANUAL_REVIEW only when no evaluation/review claim is active. Other states return 409. Withdrawal records history/audit and cancels open review work without deleting prior evidence. |
| BR-016 | History and finality | APPROVED, REJECTED and WITHDRAWN are terminal for the core application state machine. Ordinary edits/evaluate calls cannot reopen them. Post-terminal correction/rescission requires a separately reviewed future process; core manual resolution is limited to MANUAL_REVIEW. |

Precedence examples: failed KYC plus score 500 -> review; significant fraud plus DTI 55% -> review; verified KYC/fraud LOW with score 599 -> reject; score 750/DTI 35% -> approve; score 749/DTI 35% -> review; score 800/DTI 50% -> review; score 800/DTI 50.0001% -> reject. With score 599 and DTI 55%, both rejection predicates are recorded but BR-006 decides. Provider outages take the technical path before business rules can produce a result.

Product eligibility can narrow initial amount/tenure ranges. An active product's configured minimum score is validated against the published policy before release; core seed products use the same score 600 rejection floor. A later product with a stricter threshold requires an explicit policy version/rule and tests, not an undocumented second rejection condition.

## 3. State machine, evaluation and recovery

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> SUBMITTED: owner submit
    DRAFT --> WITHDRAWN: owner withdraw
    SUBMITTED --> WITHDRAWN: owner withdraw
    SUBMITTED --> VALIDATING: automatic internal evaluator or authorized recovery
    VALIDATING --> KYC_PENDING: valid persisted facts
    KYC_PENDING --> RISK_ASSESSMENT: provider response recorded
    RISK_ASSESSMENT --> FRAUD_CHECK: assessment recorded
    FRAUD_CHECK --> DECISION_PENDING: evidence snapshot complete
    DECISION_PENDING --> APPROVED: BR-008
    DECISION_PENDING --> REJECTED: BR-006 or BR-007
    DECISION_PENDING --> MANUAL_REVIEW: guard or default
    MANUAL_REVIEW --> APPROVED: assigned granted reviewer
    MANUAL_REVIEW --> REJECTED: assigned granted reviewer
    MANUAL_REVIEW --> WITHDRAWN: owner without active review claim
    VALIDATING --> PROCESSING_ERROR: technical failure
    KYC_PENDING --> PROCESSING_ERROR: technical failure
    RISK_ASSESSMENT --> PROCESSING_ERROR: technical failure
    FRAUD_CHECK --> PROCESSING_ERROR: technical failure
    DECISION_PENDING --> PROCESSING_ERROR: technical failure
    PROCESSING_ERROR --> VALIDATING: authorized retry with new claim
    APPROVED --> [*]
    REJECTED --> [*]
    WITHDRAWN --> [*]
```

KYC and fraud guards are retained while the bounded pipeline records the remaining available assessments; unavailable facts are explicitly marked and never invented. If a higher-priority review guard already resolves the business case, the orchestrator may skip unnecessary downstream providers but must still record the skipped stages, advance through defined checkpoints and explain which evidence was not used. A malformed mandatory response is a technical failure even if later rules might otherwise pass.

Core operation is synchronous: `POST /loans/{id}/submit` first atomically validates/freezes the draft and records SUBMITTED, then invokes the internal decisioning service in the same request. Automatic evaluation requires no staff click and does not grant the applicant direct assessment permissions. The bounded pipeline returns 200 after a committed APPROVED/REJECTED/MANUAL_REVIEW result, or 503 after a recorded PROCESSING_ERROR checkpoint when the database remains available. An assigned authorized evaluator/service uses `POST /decisions/{application_id}/evaluate` only to recover a stranded SUBMITTED application or explicitly retry PROCESSING_ERROR; terminal decisions cannot be reevaluated through it. No core endpoint returns 202 or relies on an in-process fire-and-forget task. If the process dies between checkpoints, staff recovery resumes the persisted state; a later durable worker may automate recovery through a reviewed ADR.

Stateful updates check `row_version` using `If-Match`; update compares the expected version and increments it. Successful application reads and mutations return the actual current revision in a quoted response `ETag`; the client copies that exact value into the next `If-Match`. Creation has no prior revision; internal checkpoint transitions use the service's current revision and fencing token rather than reusing the applicant's pre-submission version. A short claim transaction creates one RUNNING `decision_execution` per application with a fencing token and finite lease; external provider calls run outside database transactions. Each checkpoint commit verifies the fencing token, expected revision and valid source state. A concurrent evaluator, withdrawal, or stale review returns 409 without duplicate effects. A timed-out request records PROCESSING_ERROR when possible. Abrupt process death leaves an expiring claim; authorized retry first marks the expired execution failed, increments the fence, then restarts validation from recorded evidence with explicit freshness checks. An old process cannot commit after losing its fence.

Proposed provider bounds: 1-second per-attempt timeout, at most 2 total attempts for idempotent transient operations, bounded exponential backoff/jitter, and a configured overall request budget. No automatic retries for bad credentials, 400 validation, malformed schemas or non-idempotent requests without provider idempotency. The exact budget is fixed during implementation and measured against latency targets; the fast-provider P95 target does not imply that timeout scenarios finish under 2 seconds. Duplicate/out-of-order callbacks, when introduced later, require signed/provider-authenticated event IDs, deduplication and version ordering.

Every transition records previous/new state, actor/service identity, reason, UTC time, request/correlation ID and execution ID. On a database failure, the failed transaction rolls back; the caller receives a sanitized error and the last successfully committed checkpoint remains authoritative. Do not claim a failed write or audit event committed. Recovery locates expired claims or PROCESSING_ERROR states; a technical error has no `loan_decisions` business-outcome row.

## 4. Initial relational model

These editable ERDs describe proposed entities, not migrated tables. All primary identifiers are UUID; timestamps are TIMESTAMPTZ in UTC. Source API `{id}` values identify immutable version rows where applicable. `loan_products` holds one immutable row per `(product_code, version)`; `loan_applications.loan_product_id` references that row and preserves version/rate/limits snapshots. A new published policy or product gets a new version row. Effective intervals are `[from,to)` and cannot overlap for a product/policy selection key.

```mermaid
erDiagram
    users ||--o{ user_roles : receives
    roles ||--o{ user_roles : assigned
    roles ||--o{ role_permissions : permits
    permissions ||--o{ role_permissions : defines
    users ||--o{ user_permission_grants : receives
    permissions ||--o{ user_permission_grants : scopes
    loan_applications ||--o{ user_permission_grants : limits
    users ||--o{ session_families : owns
    session_families ||--o{ refresh_tokens : rotates
    users ||--o{ account_tokens : owns
    users ||--o| applicants : profiles
    applicants ||--o{ loan_applications : submits
    loan_products ||--o{ loan_applications : pins
    decision_policies o|--o{ loan_applications : pins_at_submission
    loan_applications ||--|| financial_profiles : snapshots
    loan_applications ||--o{ kyc_documents : contains
    loan_applications ||--o{ kyc_verifications : verifies
    loan_applications ||--o{ credit_assessments : assesses
    loan_applications ||--o{ fraud_assessments : screens
    loan_applications ||--o{ decision_executions : evaluates
    decision_policies ||--o{ decision_rules : contains
    decision_policies ||--o{ loan_decisions : governs
    loan_applications ||--o{ loan_decisions : explains
    loan_decisions o|--o| loan_decisions : supersedes
    loan_applications ||--o{ application_status_history : tracks
    loan_applications ||--o{ review_tasks : queues
    users o|--o{ review_tasks : assigned
    review_tasks ||--o{ review_comments : records
    users ||--o{ notifications : receives
    users ||--o{ idempotency_keys : scopes
    loan_applications ||--o{ integration_requests : invokes
    loan_applications ||--o{ outbox_events : emits
    users o|--o{ audit_logs : acts
    loan_applications {
        uuid id PK
        uuid applicant_id FK
        uuid loan_product_id FK
        uuid policy_id FK
        string application_number UK
        decimal requested_amount
        int tenure_months
        string status
        int row_version
    }
    loan_decisions {
        uuid id PK
        uuid application_id FK
        uuid policy_id FK
        uuid supersedes_decision_id FK
        string decision_outcome
        json input_snapshot
        json reason_codes
        datetime decided_at
    }
```

Draft financial profiles may be incomplete; create the application-specific profile with nullable draft fields, then validate all submission-required fields atomically. An application has many historical assessments/executions and decisions; one explicit current-decision reference identifies the latest result. The self-reference `supersedes_decision_id` is nullable and unique to prevent two concurrent overrides of one decision. Append-only retention preserves every earlier decision.

| Entities | Important fields and constraints |
| --- | --- |
| users / applicants | Unique normalized email (max 254), name max 150, password_hash TEXT, active/verified flags and positive integer security_version; increment security_version on password/role/security changes and compare it to the JWT claim on every protected request. Unique applicants.user_id; bounded contact/address references; date-of-birth and employment duration constraints. Never persist plaintext passwords. |
| roles / permissions / joins | Five unique role names; unique permission_code; composite PKs `(user_id,role_id)` and `(role_id,permission_id)`; assignment actor/time stored. Ordinary role changes invalidate/recheck authorization. |
| user_permission_grants | UUID PK; user_id, permission_id, application_id FKs NOT NULL; granted_by/time, expires_at, revoked_at; unique active `(user,permission,application)`; core override permission requires current assigned staff role/task as well as live grant. Grant cannot expand to another application. |
| session_families / refresh_tokens / account_tokens | session_families is the authoritative session record: UUID PK, user_id FK, issued_security_version, csrf_token_digest, created_at, expires_at and revoked_at; access JWT session ID and each refresh token's token_family_id reference it. Reject expired/revoked families or version mismatch even if JWT expiry is later. Refresh tokens store unique token hashes, expiry and consumed/revoked timestamps; rotation/replay revokes the family atomically. Account tokens have unique hashes, purpose VERIFY_EMAIL or RESET_PASSWORD, expiry and used_at. Plain token is delivered once through protected synthetic notification, never audit logs. |
| loan_products / decision_policies / decision_rules | Unique product_code+version and policy_name+version; constrained nonnegative rates and ordered limits; published rows immutable; effective interval constraints; unique `(policy_id,rule_code)` and priorities; typed JSON rule validation before publication. |
| loan_applications / financial_profiles | Unique application_number; FKs to applicant/product/policy; positive amount/tenure; row_version positive; currency INR; financial_profile unique application_id; income/debt/expenses >=0; score 300–900 when present; ratio NULL for zero/missing income; submission snapshot immutable. |
| kyc_documents / kyc_verifications | Private storage reference, bounded original filename, detected MIME, checksum, size, category/status/provider reference/time; configurable initial maximum 5 MB, PDF/PNG/JPEG signature+MIME checks; owned/assigned access; clean rejected/expired files. No real Aadhaar/PAN documents. |
| credit_assessments / fraud_assessments | Application and execution FKs, verified score/ratio, risk enum LOW/MEDIUM/HIGH/UNKNOWN, reason/indicator arrays, policy/rule version, frozen input facts, assessed_at; graph reference nullable until advanced integration. |
| decision_executions | Core addition: application_id, policy_id, execution_status, claim fence, lease_expiry, checkpoint, attempts, started/completed timestamps, error code and frozen input checksum; partial unique index on application_id where RUNNING; no dependency on advanced visual workflows. |
| loan_decisions | Outcome enum APPROVED/REJECTED/MANUAL_REVIEW; pinned policy/product/input references, source AUTO/MANUAL, deciding rule, ordered matched-rule trace, supersedes ID, reviewer/reason/time; unique automatic result per execution. Technical status is never an outcome value. |
| application_status_history / review_tasks / review_comments | Append-only transition facts; review assignment, priority, status, recommendation, row_version and timestamps; one open task per current review decision; bounded internal comments; manual complete and override atomically resolve the same task/result. |
| audit_logs / integration_requests | Redacted actor/action/target/time/request/correlation/outcome; integration provider/reference/status/duration/retries/error; no unnecessary raw provider bodies; application role cannot edit/delete audit records. |
| idempotency_keys | Unique `(actor_id,request_scope,idempotency_key)`; canonical request hash, current execution/result reference, status and expiry. Authenticate/authorize before returning a cached result. Preserve tombstone/conflict semantics through retention; never allow expiry to resubmit a terminal application. |
| notifications / outbox_events | Durable event ID, aggregate/application, type/template/channel, recipient, dedup key, status/retries/delivery/read times. Commit intent with the originating transaction; delivery is independently retried/deduplicated. Protect short-lived token material using a configured secret/encryption mechanism or regenerate/revoke safely; no token text in logs/general payload exports. |

Foreign keys use RESTRICT for historical users/products/policies/decisions; deactivate rather than delete. No destructive cascade of financial/audit history. Index owner+created_at+id, status+created_at+id, assigned review+status, execution state+lease, policy selection intervals, provider reference, and correlation ID; verify with measured queries. SQL uses bound parameters. Migrations supply named PK/FK/unique/CHECK constraints and reversible rollout notes; no migration number is assigned in Phase 0.

Short transaction boundaries: (1) submit/freeze+idempotency+history+audit+notification intent, (2) claim execution, (3) each validated stage/checkpoint, (4) decision+state+history+review task if needed+audit+notification intent+execution completion, (5) manual resolution+superseding decision+task+audit+intent. Provider/email calls occur outside these transactions. Core notification delivery can be invoked by a documented controlled delivery command; durable intent exists even when mail is unavailable. No core loan decision depends on successful notification delivery.

## 5. Advanced model and graph boundaries

```mermaid
erDiagram
    workflows ||--o{ workflow_versions : versions
    workflow_versions ||--o{ workflow_executions : executes
    workflow_executions ||--o{ workflow_node_executions : records
    loan_applications ||--o{ workflow_executions : evaluates
    workflow_executions o|--o{ loan_decisions : produces
    ml_models ||--o{ ml_predictions : predicts
    loan_applications ||--o{ ml_predictions : assesses
    test_runs ||--o{ test_results : contains
    test_results ||--o{ test_artifacts : evidences
    build_references ||--o{ test_runs : identifies
    requirement_references ||--o{ result_requirement_links : traces
    test_results ||--o{ result_requirement_links : covers
    test_results o|--o{ defects : discovers
```

Workflow versions store immutable validated JSON/checksum and author/publication facts. Runs pin a version; node executions record node, attempt, inputs/outputs/status/timing/errors. Reject missing/multiple starts, unreachable terminals, invalid node types/configuration and unbounded cycles before publication. ML registry stores version, artifact/checksum/feature schema/metrics; predictions reference model/input/explanation versions. Evaluate Logistic Regression baseline and Decision Tree/Random Forest/XGBoost comparisons only in the advanced phase. Model output cannot bypass mandatory policy/KYC checks.

The QA reporting entities above belong to a separate QA database/schema, with test-run/build/environment IDs and actual imported results; references are reporting links rather than cross-database foreign keys into application data. `result_requirement_links` has composite primary key `(test_result_id, requirement_reference_id)` and FKs to both reporting entities, allowing one test result to trace several requirements and one requirement to trace many results. Application processing never requires QA reporting availability.

Neo4j later projects Applicant, LoanApplication, SyntheticIdentity, Contact, Device, SyntheticBankAccount and Address nodes. Relationship types are SUBMITTED, HAS_IDENTITY, USES_CONTACT, USED_DEVICE, USES_ACCOUNT and RESIDES_AT; derive shared associations through common identifier nodes rather than materializing all applicant pairs. Use source UUID uniqueness, parameterized Cypher and idempotent MERGE. PostgreSQL remains authoritative. Transactional outbox events carry aggregate ID/version; the consumer deduplicates event IDs, ignores stale versions and records graph projection lag. There is no atomic PostgreSQL/Neo4j transaction. Stale/unavailable required graph evidence routes to documented review/error handling; recovery replays the outbox and reconciles counts/identifiers in an isolated graph test database.

## 6. Initial REST contract overview

Every route below is **PLANNED**. Prefix is `/api/v1` except the two health routes. This is an overview, not a complete executable OpenAPI specification; implementation phases add typed schemas, examples, permissions and tests for each route before exposure. `id`/`application_id` are UUID path parameters. All collection routes use `page=1&page_size=20`, maximum 100, allowlisted filters/sorts and stable `created_at,id` tie-breaking. Scoping is applied before filtering/counting. Core routes are implemented first; advanced routes must not appear functional through placeholder responses. The original endpoint inventory is preserved; five explicit method/path additions support scoped grant creation/revocation, CSRF bootstrap, summary download and private document download.

| Family / release | Exact routes after `/api/v1` | Authorization / effects |
| --- | --- | --- |
| Authentication / Core | POST `/auth/register`, `/auth/login`, `/auth/logout`, `/auth/refresh`, `/auth/verify-email`, `/auth/forgot-password`, `/auth/reset-password`; GET `/auth/me`, `/auth/csrf`; PATCH `/auth/password` | Public registration/login/recovery are rate limited; protected account actions target current account; server creates/rotates/revokes session/token records. Added GET `/auth/csrf` issues a non-cacheable pre-login or session-bound CSRF token, not an access token. |
| Users / Core | GET `/users`, `/users/{id}`; PATCH `/users/{id}`, `/users/{id}/status`; PUT `/users/{id}/roles` | Admin list/status/roles; own profile GET/PATCH allows only safe fields; admin role does not allow raw confidential application access. |
| Scoped reviewer grants / Core addition | POST `/users/{id}/permission-grants`; DELETE `/users/{id}/permission-grants/{grant_id}` | Admin records/revokes scoped decision:override grant with application/reason/expiry; no self-service grant. New routes support the explicit review control absent from the original endpoint list. |
| Products / Core | GET `/loan-products`, `/loan-products/{id}`; POST `/loan-products`, `/loan-products/{id}/publish`; PATCH `/loan-products/{id}` | Active catalog for authorized users; admin mutates drafts/publishes new immutable versions; PATCH published version conflicts. |
| Loans / Core | POST `/loans`; GET `/loans`, `/loans/{id}`; PATCH `/loans/{id}`; POST `/loans/{id}/submit`, `/loans/{id}/withdraw`; GET `/loans/{id}/history`, `/loans/{id}/decision`, `/loans/{id}/summary`; POST `/loans/calculate-emi` | Applicant owns create/edit/submit/withdraw; submission automatically invokes the internal evaluator after committing SUBMITTED, without applicant assessment privilege. Reads remain own/assigned scope. Added GET `/loans/{id}/summary` downloads the authorized synthetic summary. Calculator returns an estimate without committing a loan; register literal routes before overlapping parameter routes. |
| KYC / Core | POST `/kyc/{application_id}/documents`; GET `/kyc/{application_id}/documents`, `/kyc/{application_id}/documents/{document_id}`; POST `/kyc/{application_id}/verify`, `/kyc/{application_id}/retry`; GET `/kyc/{application_id}/status` | Owner upload/list within allowed state; assigned authorized verifier/service performs verification/retry. Added document GET checks document belongs to the scoped application and streams private content safely with no public file URL. |
| Risk / Core plus advanced simulation | POST `/risk/{application_id}/assess`; GET `/risk/{application_id}`; POST `/risk/simulate` | Assigned analyst/evaluator reads/writes assessments using frozen facts; non-committing simulation is advanced, authorized synthetic scope only. |
| Fraud / Core plus advanced graph | POST `/fraud/{application_id}/assess`; GET `/fraud/{application_id}`, `/fraud/alerts`, `/fraud/{application_id}/relationships` | Assigned analyst/evaluator assessment; scoped alerts; relationships advanced. Applicant receives only permitted explanation, not full fraud indicators. |
| Policies / Core plus advanced simulation | GET `/policies`, `/policies/{id}`; POST `/policies`, `/policies/{id}/publish`, `/policies/{id}/archive`, `/policies/{id}/simulate`; PATCH `/policies/{id}` | Admin configuration; authorized analyst simulation advanced; archive affects future selection, never existing references. |
| Decisions / Core | POST `/decisions/{application_id}/evaluate`; GET `/decisions/{id}`, `/decisions/{id}/explanation`; POST `/decisions/{id}/override` | Direct evaluate is authorized staff/service recovery for stranded SUBMITTED or PROCESSING_ERROR only; applicants rely on automatic submit evaluation. Owner gets filtered own result; assigned granted reviewer can resolve initial review decision with audit/history. |
| Workflows / Advanced | POST `/workflows`; GET `/workflows`, `/workflows/{id}`; POST `/workflows/{id}/versions`; PATCH `/workflow-versions/{id}`; POST `/workflow-versions/{id}/validate`, `/workflow-versions/{id}/publish`, `/workflow-versions/{id}/simulate`, `/workflow-versions/{id}/execute`; GET `/workflow-executions/{id}`, `/workflow-executions/{id}/nodes` | Admin authors/publishes; authorized analyst simulates; evaluator executes permitted version; in-flight runs stay pinned. |
| Reviews / Core | GET `/reviews`, `/reviews/{id}`; POST `/reviews/{id}/assign`, `/reviews/{id}/comments`, `/reviews/{id}/complete` | Assigned staff read/comment/recommend; authorized task manager assigns; complete records recommendation or atomically finalizes through the same grant/revision/idempotency checks as override. Completing a recommendation alone never approves. |
| ML / Advanced | POST `/ml/predict`; GET `/ml/models`, `/ml/models/{id}`, `/ml/predictions/{id}/explanation` | Authorized risk/service scope; model inputs constrained/versioned; no applicant-supplied arbitrary artifact path. |
| Dashboard / Core summary, advanced detail | GET `/dashboard/summary`, `/dashboard/loan-trends`, `/dashboard/risk-distribution`, `/dashboard/processing-times`, `/dashboard/fraud-summary` | Scope by owner, assigned work or authorized aggregate; advanced metrics appear only with implemented underlying data. |
| Audit / Core | GET `/audit/logs`, `/audit/logs/{id}` | Authorized admin redacted audit; no mutation route. |
| Notifications / Advanced UI | GET `/notifications`; PATCH `/notifications/{id}/read` | Own messages/read state only; core durable synthetic delivery does not depend on the notification-center UI. |
| QA reporting / Advanced UI | GET `/qa/test-runs`, `/qa/test-runs/{id}`, `/qa/summary`, `/qa/defects` | Authorized QA/report access; real imported results; separate reporting store. |
| System / Core | GET `/system/version`; GET `/health/live` and `/health/ready` outside API prefix | Public health returns minimal status; version/build detail authorized; readiness returns 503 when required database is unavailable and never leaks credentials/host inventory. |

Object reads outside scope return 404 to avoid existence disclosure; action permission failures return 403. Input-validation errors use 422, business-request errors 400, stale revision/state/key conflicts 409, missing/invalid auth 401, body too large 413, unsupported media 415, throttling 429, unexpected failures 500 and required dependency outages 503. Creation returns 201; synchronous writes/read return 200; successful grant deletion/logout may return 204 without a response body. No core 202. All responses include an `X-Request-ID` header; application-resource reads/successful mutations include the current revision in `ETag`. JSON body-bearing responses use the shapes below; authorized summary/document downloads use declared media types and safe attachment filenames instead of a JSON envelope. Requests may supply a bounded valid correlation ID; server generates one otherwise.

Browser authentication uses a short-lived JWT access cookie and a rotating opaque refresh cookie; both are HttpOnly, have deliberate narrow paths and SameSite attributes, and use Secure in HTTPS deployments. No access or refresh token is persisted in browser JavaScript storage or returned for Bearer use by the browser. Loopback HTTP exceptions are development-only configuration. All cookie-authenticated writes require an allowlisted Origin plus a session-bound CSRF token in a custom header; pre-login CSRF issuance also protects login/register. CORS uses exact origins with credentials, never wildcard. Current account status/grants/session version are checked so disable/revocation takes effect before JWT expiry. Refresh/recovery secrets are hashed server-side and never logged. Public recovery responses do not reveal account existence. The API overview additionally requires a minimal GET `/auth/csrf` contract for pre-login/session-bound CSRF issuance; it carries no authentication token and must not be cached publicly.

Protected mutations send authentication cookies with credentialed requests, `Content-Type`, `X-CSRF-Token`, `X-Request-ID`, and, where stateful, `If-Match` and `Idempotency-Key`. Submission/evaluation/override key scope includes actor, operation, application and canonical request hash. Same key+same request returns the original committed result; changed body or expected-revision reuse returns 409; active duplicate execution returns 409 with a safe retry indicator. Idempotency lookup occurs before rejecting a completed retry for its now-stale `If-Match`, after authentication/scope checks. Cached responses retain the revision committed by that operation; before a new mutation, read the latest application ETag instead of assuming a historical retry response is current. Evaluate/override/review-finalization If-Match values refer to the application's revision obtained from its authorized read, alongside any separately documented task revision. One automatic decision per execution and one active claim enforce concurrency independently of key retention. Retry after PROCESSING_ERROR uses a new key/execution and explicit authorization; it cannot rewrite the previous attempt.

### Synthetic contract examples

Calculator request: `POST /api/v1/loans/calculate-emi`, JSON `{"principal":"120000.00","annual_interest_rate":"0.0000","tenure_months":12}`. Expected 200 body:

```json
{"data":{"emi":"10000.00","currency":"INR","estimated_total_repayment":"120000.00"},"request_id":"00000000-0000-4000-8000-000000000101"}
```

Submission request: `POST /api/v1/loans/00000000-0000-4000-8000-000000000201/submit` with authentication cookies and a valid `X-CSRF-Token`, `If-Match: "3"`, `Idempotency-Key: demo-submit-201`, JSON `{"accepted_demo_terms":true}`. The revision "3" is an illustrative previously read ETag, not a promised draft revision. For the verified low-risk fixture, the expected 200 body after automatic synchronous evaluation is illustrated below; its response ETag carries the actual final revision after recorded mutations. No exact final revision is predicted:

```json
{"data":{"application_id":"00000000-0000-4000-8000-000000000201","application_number":"LQA-DEMO-000201","status":"APPROVED","outcome":"APPROVED","reason_codes":["APPROVED_LOW_RISK"],"product_version":1,"policy_version":1},"request_id":"00000000-0000-4000-8000-000000000102"}
```

Authorized recovery evaluation uses `POST /api/v1/decisions/00000000-0000-4000-8000-000000000201/evaluate` with current If-Match and a separate key; body `{"retry":true}` for a failed attempt. For a recovered zero-rate fixture with verified score 800/KYC VERIFIED/fraud LOW, expected 200 includes the resulting decision and pinned versions. A successful mutation also returns the current revision in its response ETag for the next If-Match. On a provider timeout during submission or recovery, the expected 503 shape is:

```json
{"error":{"code":"REQUIRED_PROVIDER_UNAVAILABLE","message":"Application processing could not complete.","details":[{"field":"application_id","message":"Processing is recorded as PROCESSING_ERROR; an authorized retry is required."}]},"request_id":"00000000-0000-4000-8000-000000000103"}
```

Invalid amount expected 422 uses `error.code:"VALIDATION_ERROR"` and `details:[{"field":"requested_amount","message":"Amount is outside the configured range."}]`. Stale `If-Match` expected 409 uses `error.code:"STALE_VERSION"`. No stack trace, provider credential or full raw payload is returned. Collection success is `{"data":{"items":[],"page":1,"page_size":20,"total":0},"request_id":"..."}`; total is calculated only within the caller's scope.

Manual resolution request: `POST /api/v1/decisions/{initial_review_decision_id}/override`, assigned granted staff, current If-Match and unique key, JSON `{"outcome":"APPROVED","reason":"Synthetic evidence reviewed; demonstration checks satisfied."}`. Expected 200 contains a **new** decision ID, `supersedes_decision_id`, `reason_codes:["MANUAL_OVERRIDE"]`, reviewer ID, policy version and timestamp; original review decision remains queryable. Grant missing ->403; wrong assignment/inaccessible record ->404; missing reason ->422; already resolved/stale ->409. Tests must verify no duplicate decision, complete audit, and no silent final-state rewrite.

## 7. Domain review gate and verification plan

- [ ] Review decimal string/scale/rounding contracts, zero-income semantics and independent zero-rate examples.
- [ ] Accept explicit BR precedence, 599/600/749/750 score and 35%/50% ratio boundaries, KYC/fraud uncertainty and outage handling.
- [ ] Verify all state transitions, terminal restrictions, claim fencing, retry freshness and review/withdrawal races are testable.
- [ ] Review immutable product/policy selection, historical replay and append-only manual supersession.
- [ ] Review core/advanced entities, grants, constraints, indexes, transaction boundaries and retention restrictions before migration design.
- [ ] Confirm endpoint overview matches the supplied families, with explicitly identified grant additions and no implied asynchronous worker.
- [ ] Later verify with business-rule unit tests, API contracts, actual PostgreSQL transaction/concurrency tests and independent UI/E2E evidence. No such tests ran in Phase 0.

Interview connection: transactions protect local database invariants; an outbox extends reliable delivery without claiming a distributed transaction. Optimistic revisions reject stale users; execution fencing also prevents a timed-out process from committing after ownership changes. A reasoned business rejection is a successful decision result; a provider outage is a technical failure and cannot establish applicant ineligibility.
