# Implemented API inventory

Updated **16 December 2026, Asia/Calcutta**. Application version **0.1.0**. There are **49 application operations**: three health/version, sixteen authentication/account, twelve product/applicant/loan, two financial, eight KYC and eight decision/policy operations. Two generated documentation routes are separate. The domain design remains a proposal for endpoints/modules beyond this implemented inventory.

## Health and metadata

| Method | Route | Implemented behavior | Authorization |
| --- | --- | --- | --- |
| GET | `/health/live` | 200 process liveness, independent of database availability. | Public local endpoint. |
| GET | `/health/ready` | Actual PostgreSQL `SELECT 1`; 200 ready or safe 503 `DATABASE_UNAVAILABLE`. | Public local endpoint; no connection credentials. |
| GET | `/api/v1/system/version` | Application name, version and `development`/`test` environment. | Public local metadata; QA checks the environment before running. |

## Authentication and accounts

All routes below start with `/api/v1`. Every POST, PATCH and PUT requires a trusted `Origin` and a signed `lqa_csrf` cookie matching `X-CSRF-Token`. Protected mutations also validate the session binding. Login/refresh return access and refresh credentials only through HttpOnly cookies. See [the authentication guide](../authentication/phase-3-authentication.md) for cookie paths, CSRF recovery and token expiry.

| Method | Route | Request fields | Success and authorization |
| --- | --- | --- | --- |
| GET | `/auth/csrf` | None. | 200 `data.csrf_token`, `requires_reauthentication`; sets/reuses signed CSRF cookie. Public; foreign explicit Origin is rejected. |
| POST | `/auth/register` | `email`, `full_name`, `password`, `confirm_password`, `accepted_privacy_terms=true`. | 201 `data.user`; creates active, unverified Applicant and local verification notification. Public with CSRF. |
| POST | `/auth/verify-email` | `token`. | 200 message; consumes valid verification credential. Public with CSRF. |
| POST | `/auth/resend-verification` | `email`. | 200 generic eligible-or-unknown message; replaces eligible verification credentials. Public with CSRF. |
| POST | `/auth/forgot-password` | `email`. | 200 generic eligible-or-unknown message; queues eligible reset notification. Public with CSRF. |
| POST | `/auth/login` | `email`, `password`. | 200 `data.user` and `csrf_token`, access/refresh/CSRF cookies; requires active verified account. Public with CSRF. |
| POST | `/auth/refresh` | No declared body; uses refresh cookie. | 200 same response shape as login; consumes old refresh and rotates refresh/CSRF. Refresh replay revokes its family. |
| POST | `/auth/logout` | No declared body. | 204, revokes current family and clears cookies. Accepts valid access session or refresh fallback; requires matching CSRF for an existing family. |
| POST | `/auth/reset-password` | `token`, `new_password`, `new_password_confirmation`. | 204, changes password, revokes all target sessions/account tokens, clears cookies. Public with CSRF and valid reset credential. |
| PATCH | `/auth/password` | `current_password`, `new_password`, `new_password_confirmation`. | 204, changes own password, revokes all sessions/account tokens and clears cookies. Authenticated with bound CSRF. |
| GET | `/auth/me` | None. | 200 `data.user_id`, `email`, `full_name`, `roles`, `permissions`. Authenticated. |
| GET | `/users` | Query `page` (default 1, minimum 1), `page_size` (default 20, 1 to 100). | 200 `data.items`, `total`, `page`, `page_size`; stable newest-first creation/UUID order. Administrator plus `user:manage`. |
| GET | `/users/{user_id}` | UUID path value. | 200 account object; own account or Administrator plus `user:manage`. Other unpermitted lookups return 404. |
| PATCH | `/users/{user_id}` | `full_name` only. | 200 account object; own UUID plus `profile:manage_own` and bound CSRF. Extra fields rejected; other UUID returns 404. |
| PATCH | `/users/{user_id}/status` | `is_active` boolean. | 200 account object; Administrator plus `user:manage` and bound CSRF. Actual change revokes target credentials. |
| PUT | `/users/{user_id}/roles` | `roles`: unique list of 1 to 5 known role codes. | 200 account object; Administrator plus `role:manage` and bound CSRF. Actual membership change revokes target credentials. |

Role codes are `APPLICANT`, `LOAN_OFFICER`, `RISK_ANALYST`, `ADMINISTRATOR` and `QA_ENGINEER`. Public bodies reject undeclared fields. Password length is 12 to 128 characters; confirmation must match. Account objects expose `id`, `email`, `full_name`, `is_active`, `email_verified`, `roles`, `created_at` and `updated_at`; password hashes/security versions are omitted. Principal responses under login/refresh `data.user`, and directly under `/auth/me` `data`, use `user_id` and include current permissions.

JSON responses use `{data, request_id}` or `{error: {code, message}, request_id}` with matching `X-Request-ID`. A 204 response has no JSON body. Authentication/account responses are marked `no-store`. Validation returns a safe 422 without echoing submitted credentials. Common failures are 400 `invalid_token`, 401 `invalid_credentials`/`unauthenticated`, 403 `csrf_rejected`/`forbidden`, 404 `not_found`, 409 `registration_unavailable`, 429 `rate_limited` with `Retry-After`, and 503 `storage_unavailable`/`reference_data_unavailable`. Unexpected failures use safe 500 `INTERNAL_ERROR`. The guide explains recovery and database-backed rate limits.

## Products, applicants and loans

All paths below start with `/api/v1`. Product reads require `product:read`. Applicant and loan operations require the live `APPLICANT` role plus their corresponding own-resource permission. Staff roles receive no implicit applicant access. All writes, including validation, require the existing bound CSRF/Origin checks. Cross-owner loan UUIDs return 404.

| Method | Route | Request | Implemented success |
| --- | --- | --- | --- |
| GET | `/products` | `page`, `page_size` (default 20, maximum 100). | 200 paginated current published catalog. |
| GET | `/products/{product_id}` | UUID. | 200 current product; unavailable product returns 404. |
| GET | `/applicants/me` | None. | 200 own profile and ETag; absent profile is a non-persisted empty view at revision 0. |
| PATCH | `/applicants/me` | Profile fields; `If-Match`. | 200 saved profile/new ETag; creates the first persisted profile if revision is 0. |
| POST | `/loans` | Optional `loan_product_id`; `Idempotency-Key`. | 201 owned DRAFT, application reference, ETag and Location. |
| GET | `/loans` | `page`, `page_size`, optional uppercase `status`, reference `search` (maximum 100). | 200 owned paginated results; filters cannot widen ownership. |
| GET | `/loans/{loan_id}` | UUID. | 200 detail and ETag, using frozen inputs after submission. |
| PATCH | `/loans/{loan_id}` | Draft fields; `If-Match`. | 200 saved draft/new ETag; only DRAFT can be edited. |
| POST | `/loans/{loan_id}/validate` | Empty object; bound CSRF. | 200 `{valid, errors:[{field,code,message}]}`; completeness only, no eligibility decision. |
| GET | `/loans/{loan_id}/history` | `page`, `page_size`. | 200 chronological paginated events, coded reasons and withdrawal reason. |
| POST | `/loans/{loan_id}/submit` | `accepted_demo_terms=true`; `If-Match`, `Idempotency-Key`. | 200 SUBMITTED, frozen inputs and `assessment_available=false`; application recorded without an offer or promised worker. |
| POST | `/loans/{loan_id}/withdraw` | Nonempty `reason` up to 255 characters; `If-Match`. | 200 WITHDRAWN from DRAFT or SUBMITTED, new ETag/history. |

Copy the strong quoted ETag into `If-Match`, for example `"2"`. The profile and each application have independent revisions. Missing revision returns 428 `revision_required`, malformed revision 422 `invalid_revision`, and stale revision 409 `revision_conflict`. Responses expose ETag, Location and Idempotent-Replayed through allowed-origin CORS. All loan/profile/catalog responses are `no-store`.

Creation/submission keys must match `[A-Za-z0-9][A-Za-z0-9._:-]{0,127}`. Missing keys return 400 `idempotency_key_required`; malformed keys return 422 `invalid_idempotency_key`. Reuse the same actor/scoped key and canonical request to recover the original payload and ETag, with `Idempotent-Replayed: true`. A changed request conflicts with 409 `idempotency_conflict`. Authorization/ownership are rechecked before replay. A replay can show the original SUBMITTED state after subsequent withdrawal; GET returns the current state. Successful effects, history, audit and the saved replay result commit together.

Profile fields are `date_of_birth`, `employment_type`, `employment_months`, `synthetic_phone` and `synthetic_address_reference`. Draft fields are `loan_product_id`, `requested_amount`, `tenure_months`, `purpose`, `synthetic_kyc_reference` and nested `financial_profile` (`monthly_income`, `existing_monthly_debt`, `monthly_expenses`, `declared_credit_score`). PATCH omission preserves a field; explicit null clears nullable data. Unknown fields and empty PATCH bodies fail. Money uses decimal strings, never JSON floats. The [Phase 5 guide](../loans/phase-5-loan-management.md) contains exact age, precision, product and synthetic-reference rules, error recovery, files and Windows commands. [ADR 0002](../architecture/adr-0002-phased-loan-submission.md) records the boundary before calculations, KYC uploads and decision execution.

## Financial calculations

| Method | Route (under `/api/v1`) | Request and authorization | Implemented success |
| --- | --- | --- | --- |
| POST | `/loans/calculate-emi` | Authenticated `product:read`, bound CSRF and trusted Origin. Strict scenario body described below. | 200 educational estimate, full summary, paginated schedule and requested remaining principal; creates no application. |
| GET | `/loans/{loan_id}/calculation` | Applicant plus `loan:read_own`, own UUID. No client rate/result override. | 200 authoritative calculation from saved draft/current product, frozen submission result, or explicitly labeled legacy frozen-input recomputation; ETag/current loan revision included. |

Both accept query `page` (default 1, 1–1,000,000), `page_size` (default 20, 1–100) and `paid_installments` (default 0, integer 0 through that calculation's tenure, hard maximum 360). Oversized/negative parameters return safe 422; paid installments beyond the tenure returns `invalid_installment`. Schedules have at most 360 rows. `schedule` contains `items`, `page`, `page_size`, `total`; `remaining_principal` gives `after_installment` and its amount. All monetary response values are decimal strings; all financial responses are no-store.

Scenario body requires `principal` (INR decimal string, 10,000–5,000,000), `annual_interest_rate` (percentage string, 0–100 with up to four decimals) and `tenure_months` (integer 1–360). Optional `monthly_income`, `existing_monthly_debt` and `monthly_expenses` must all be supplied together as nonnegative monetary strings or all be absent/null. Optional `processing_fee_percent` is a percentage string 0–5 with up to four decimals, default zero. Zero means no fee assumed. Only an upfront deduction and equally spaced end-of-month payments are supported; undeclared result/risk/fee-timing fields are rejected. Owned calculations retain the selected product's narrower application bounds and assume zero fees because current products define no fee.

Response includes `algorithm_version=DEMO-FIN-1`, rounding policy, inputs, summary, affordability, effective-cost convention, paginated schedule, remaining principal, warnings, input source, loan/product revisions where relevant, `stored_at_submission` and `assessment_available=false`. Summary distinguishes regular EMI/final installment, theoretical repayment/interest, reconciled scheduled repayment/interest, processing fee, net proceeds and scheduled total cost. DTI bands use exact cross-products, even when the twelve-decimal display rounds onto a threshold. Zero income returns null ratios and ZERO_INCOME_REVIEW as a calculation indication without changing application status.

Input source is SCENARIO, SAVED_DRAFT, FROZEN_SUBMISSION or LEGACY_SUBMISSION_RECOMPUTED. An incomplete owned calculation returns 422 `incomplete_calculation`; an unavailable selected product returns 409 `product_unavailable`. New submission schema version 2 stores the complete calculation and bounded schedule under `submission_snapshot.financial_calculation` in the existing atomic submit transaction. Historical schema-version-1 snapshots and their original idempotency responses are not rewritten. Legacy calculation reads are labeled as current-algorithm recomputation, with `stored_at_submission=false`.

These are declared-input estimates, not underwriting, offers or regulatory APR. Large final adjustments are disclosed. See [ADR 0003](../architecture/adr-0003-versioned-financial-calculations.md), [the financial guide](../finance/phase-6-financial-calculations.md) and [verification results](../testing/phase-6-verification.md) for precise formulas, conventions, examples and limits.

## Controlled synthetic KYC

All routes below start with `/api/v1/kyc`. They require the current Applicant role, `kyc:manage_own` and ownership of the application. Other roles have no implicit document access; a foreign application/document UUID returns 404. Mutations require bound CSRF/Origin, a quoted **KYC case** If-Match revision and an Idempotency-Key. This revision is independent of the loan ETag. An absent case has revision 0 without creating a row.

| Method | Route | Implemented behavior |
| --- | --- | --- |
| GET | `/{application_id}/status` | 200 case/evidence revision, effective and recorded status, current documents/verification, missing required types, capabilities and configured limits. |
| GET | `/{application_id}/templates/{document_type}` | 200 private generated PDF/PNG/JPEG attachment bound to this application's synthetic metadata. Query: synthetic_identity_reference, expires_on and format. |
| POST | `/{application_id}/documents` | 201 controlled-template upload. Raw binary body, matching Content-Type and X-File-Name; query: document_type, synthetic_identity_reference, expires_on, format. Scope/CSRF checks finish before reading the body; actual streamed bytes enforce the size limit. |
| GET | `/{application_id}/documents` | 200 paginated metadata, including replaced versions and content availability. No public URL or encrypted bytes. |
| GET | `/{application_id}/documents/{document_id}` | 200 authorised private attachment; generated safe name, detected MIME, no-store/nosniff. Expired/purged content returns 410. |
| POST | `/{application_id}/verify` | Empty JSON object. Commits a fenced pending operation, performs the bounded identity mock outside actor/loan locks, then records a typed result. 200 for business outcomes; durable 503 for technical unavailability. |
| POST | `/{application_id}/retry` | Empty JSON object and new operation key. Explicit recovery for SERVICE_UNAVAILABLE or an expired pending lease; original failed key still replays its original result. |
| GET | `/{application_id}/verifications` | 200 paginated operation history, pinned evidence version and sanitized provider attempts/correlation IDs. |

Categories are SYNTHETIC_IDENTITY, MOCK_PAN, ADDRESS_PROOF, INCOME_PROOF and EMPLOYMENT_PROOF. Required categories follow the selected/frozen product. Identity references must match `SYN-ID-[A-Z0-9][A-Z0-9-]{0,42}`. Expiry is valid through its UTC date; metadata dates are limited to ten years before/after the current UTC date. Formats are `pdf`, `png`, `jpeg` (JPEG filename extensions `.jpg`/`.jpeg`). Only unchanged server-generated templates for those exact inputs are accepted, not arbitrary or real identity files.

The initial file cap is **5,242,880 bytes (5 MiB)**, configurable within bounded limits. X-File-Name is a synthetic ASCII basename, never a path. Content-Length is checked early, and streamed bytes are checked independently. MIME, extension, signature and canonical contents must agree. Encryption keys stay private; content is encrypted in PostgreSQL BYTEA and is served only as an attachment. Allowed origins can read Content-Disposition through CORS. Upload/verification results expose the KYC ETag and Idempotent-Replayed.

Metadata/history lists use page default 1 and page_size default 20/maximum 100. A case shows at most the five current document categories; lifetime upload count is configured, initially 20. A new category version invalidates the current check. The KYC states are NOT_SUBMITTED, PENDING, VERIFIED, FAILED, EXPIRED, MANUAL_REVIEW and SERVICE_UNAVAILABLE; loan status/calculation/submission snapshots remain unchanged and assessment remains unavailable.

Technical 503 includes a safe `kyc_provider_unavailable` error and recorded KYC data. An exact authorized failed-key replay returns that original 503/data/revision without another provider call. An active duplicate claim conflicts; after lease expiry recovery uses the retry route and a new key. Evidence changes, withdrawal, lease/fence changes or authorization revocation prevent a late reply publishing VERIFIED. Duplicate synthetic identities across owners produce a review indicator without another owner's details, never an allegation of fraud.

Common additional failures: 400 empty_document/invalid_upload/upload_interrupted, 408 upload_timeout, 413 document_too_large, 415 unsupported_document_type, 422 invalid_filename/invalid_document_metadata/synthetic_template_required/validation_error, 409 duplicate_document/document_limit_reached/verification_in_progress/revision_conflict/idempotency_conflict, and 410 document_expired/document_unavailable. No API accepts provider outcome/scenario fields. Isolated operator-written test fixtures select failures outside the applicant interface.

See [ADR 0004](../architecture/adr-0004-controlled-synthetic-kyc.md), [the Phase 7 guide](../kyc/phase-7-synthetic-kyc.md) and [execution results](../testing/phase-7-verification.md) for privacy, replay, provider/retention conventions and limits. Assigned manual review, real providers, asynchronous callbacks and decision execution remain outside this phase.

## Synthetic decisions and policies

| Method | Route | Implemented behavior | Authorization |
| --- | --- | --- | --- |
| POST | `/api/v1/loans/{application_id}/submit-assessment` | Validate/freeze new submission, pin policy, claim and synchronously run bounded assessment. 200 committed automatic outcome; recorded technical failure returns 503/PROCESSING_ERROR without a decision. | Applicant/loan:submit_own, ownership, bound CSRF/Origin, quoted loan If-Match and scoped Idempotency-Key. |
| POST | `/api/v1/decisions/{application_id}/evaluate` | Explicit recovery of stranded SUBMITTED/PROCESSING_ERROR or expired claim. Active/terminal conflict; new fenced execution preserves old responses. | Active assigned Risk Analyst/decision:evaluate, bound CSRF/Origin, current quoted revision and a new key. |
| GET | `/api/v1/loans/{application_id}/decision` | Own public outcome/reasons, assessed values and policy/algorithm references; no raw fraud/provider evidence. | Applicant/loan:read_own and ownership. |
| GET | `/api/v1/decisions/{application_id}/evidence` | Current application revision/ETag, up to 20 latest executions, input/evidence snapshots and sanitized attempts; full decision trace. | Assigned Risk Analyst/decision:evaluate; no role-only staff access. |
| POST | `/api/v1/decisions/{application_id}/replay` | Recompute frozen policy/facts with the supported original algorithm; return matches_original without a new decision. | Assigned evaluator plus policy:simulate and bound CSRF/Origin. |
| GET | `/api/v1/policies` | Published definitions/checksums/effective starts/authors, pages of 20. | policy:manage or policy:simulate. |
| POST | `/api/v1/policies` | Publish the next immutable typed version with compatible approval/rejection guards, server author/effective time and durable same-key 201 replay. | policy:manage, bound CSRF/Origin and Idempotency-Key; no direct evaluation grant. |
| POST | `/api/v1/policies/simulate` | Hypothetical candidate/facts evaluation labeled SIMULATION; no persisted live decision. | policy:simulate and bound CSRF/Origin. |

The portal uses submit-assessment. The earlier `/loans/{loan_id}/submit` remains record-only compatibility; an old key never silently starts assessment. Provider attempts/checkpoints commit outside external waits, finalization rechecks authorization/claim/evidence and completed results are immutable. Only a guarded owner helper configures recovery assignments; no role/override is granted. Policy author keys do not use the loan-specific idempotency resource FK. Decisions use controlled mock credit/income/fraud, frozen declared debt and frozen server payment; these are educational facts, not real provider verification or a loan offer. Current states include automatic APPROVED/REJECTED/MANUAL_REVIEW and technical PROCESSING_ERROR. Assigned manual resolution, work queues and outcome notifications remain pending.

All decision/policy responses are no-store/nosniff. See [the Phase 8 guide](../decisions/phase-8-risk-and-decisions.md), [ADR 0005](../architecture/adr-0005-versioned-synthetic-decisions.md) and [observed verification](../testing/phase-8-verification.md).

## Generated documentation and local usage

| Method | Route | Behavior |
| --- | --- | --- |
| GET | `/api/v1/docs` | Local Swagger UI generated from the implemented routes. |
| GET | `/api/v1/openapi.json` | Generated OpenAPI document. |

Swagger does not waive cookie/header/Origin checks. The [Phase 4 account portal](../frontend/phase-4-design-system.md) implements these account journeys. Allowed frontend origins can read `Retry-After` for rate-limit guidance. Empty refresh credentials are rejected before a shared empty-identity rate bucket can be created. No authentication credentials are seeded, and the optional interactive administrator CLI creates a new account only when the operator explicitly runs it.

From PowerShell while the development backend runs:

```powershell
Invoke-RestMethod 'http://127.0.0.1:8000/health/ready' | ConvertTo-Json -Depth 4
```

When connected, `data.status` is `ready` and `data.database` is `connected`. Request IDs are generated or validated per request; sample values are not execution evidence. See [authentication setup](../authentication/phase-3-authentication.md), [migration history](../database/migration-history.md) and [actual verification](../testing/phase-3-verification.md).
