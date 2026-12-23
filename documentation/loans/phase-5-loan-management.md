# Phase 5: loan application management

Updated **5 December 2026, Asia/Calcutta**. This guide explains the implemented Phase 5 boundary. Execution outcomes and retained report paths belong in [the Phase 5 verification record](../testing/phase-5-verification.md); commands below are instructions, not evidence that a particular run passed.

An Applicant can browse the current demonstration catalog, save a synthetic applicant profile, create and resume owned drafts, validate required data, record a submission and withdraw an eligible application. Submission returns **200, `status=SUBMITTED`, `assessment_available=false`**. It records the application; no eligibility result, credit offer, repayment estimate or background processing promise is made. [ADR 0002](../architecture/adr-0002-phased-loan-submission.md) explains this staged boundary and the later integration obligations.

## Start and verify on Windows

Use PowerShell from the project root. The existing locked environments and project PostgreSQL cluster are reused; no new Phase 5 dependency is required.

```powershell
Set-Location -LiteralPath 'D:/Automated Loan Decisioning QA Framework'
& './scripts/setup-local.ps1' -PythonExe 'D:/Anaconda/python.exe'
& './scripts/migrate-database.ps1' -Environment development
& './scripts/migrate-database.ps1' -Environment test
& './scripts/seed-data.ps1' -Environment development
& './scripts/seed-data.ps1' -Environment test
```

For a first setup, add `-InstallDependencies` to `setup-local.ps1` and follow [the environment guide](../environment/phase-1-setup.md). Setup preserves generated credentials, signing keys and existing data. Migration commands apply reviewed revisions; seed commands reconcile reference products and permissions without creating accounts or passwords.

Start these in two separate project-root terminals:

```powershell
& './scripts/start-backend.ps1'
```

```powershell
& './scripts/start-frontend.ps1'
```

Open http://127.0.0.1:5173. Register a synthetic account, verify it through the private local email capture and sign in as described in [the authentication guide](../authentication/phase-3-authentication.md). The backend documentation is http://127.0.0.1:8000/api/v1/docs. There is no default Applicant or administrator account.

To run the current gate, stop interactive services using ports 5173/8001, keep PostgreSQL running, and execute:

```powershell
& './scripts/verify-phase5.ps1'
```

This builds the frontend; checks backend dependencies, lint, formatting and strict types; runs backend tests; checks both migration heads and drift; and runs independent PostgreSQL, live HTTP and Edge browser suites. The HTTP/browser wrappers start their own test API on 8001 and the browser wrapper owns Vite on 5173. They stop those owned processes afterward. Reports use `phase5-*` labels, preserving accepted Phase 4 reports. Ordinary verification never resets the database.

For a focused browser investigation:

```powershell
& './backend/.venv/Scripts/python.exe' './scripts/run_frontend_tests.py' --phase phase5 --match loan
```

Focused runs write `phase5-browser-targeted.*`; they do not replace the full gate. Stop foreground development services with Ctrl+C. `scripts/stop-local-database.ps1` stops only this project's PostgreSQL cluster and preserves its data.

## Work through the interface

The navigation adds **Loan products**, **Applications** and **Applicant details** for the appropriate permissions. The Overview reads actual owned recent applications rather than displaying fabricated counts.

| Route | Purpose |
| --- | --- |
| `/products` | Current published personal, education, business, vehicle and home product versions, their actual limits and published rates. |
| `/applicant-profile` | Save the shared synthetic applicant details used by drafts. |
| `/applications` | List owned records, search by application reference, filter by status and move through pages. |
| `/applications/new` | Select an optional current product and explicitly create one draft. |
| `/applications/{id}/edit` | Resume the five-step editor for an owned DRAFT. |
| `/applications/{id}` | View saved/frozen details, chronological history and eligible withdrawal controls. |

Creating a draft is an explicit button action. The browser keeps its request key in memory if the creation response is uncertain and offers **Retry draft creation**. Keep the same logical request when retrying. After a full reload, inspect Applications before starting another draft because a reload discards that in-memory retry reference.

The editor steps are:

1. **Applicant details:** date of birth, employment type/months, synthetic phone and address references. Full name and email come from the signed-in account.
2. **Financial profile:** monthly income, existing monthly debt, monthly expenses and declared credit score. These are unverified declarations.
3. **Loan requirements:** current product, requested INR amount, tenure and purpose. The API also enforces narrower product bounds.
4. **Synthetic KYC:** an explicitly synthetic evidence reference. This step has no file upload or verification result.
5. **Review and submit:** review saved inputs and the published rate, validate completeness, accept demonstration terms and submit.

**Save draft** permits incomplete required data so the user can resume later. **Save and continue** validates the displayed step before saving. **Validate application** reports missing/invalid required data without submitting. A successful completeness check is not an eligibility assessment. Loan and shared applicant-profile writes are separate HTTP transactions: if the profile saves but the loan save fails, the profile change remains saved and the interface reports the failed operation.

Unsaved edits stay in component memory and are indicated visibly. A document unload warns about unsaved changes; internal navigation is not blocked. Save before leaving a step or route. Reconnecting keeps the open editor mounted. When a loan save returns a more recent shared profile, the form and its revision are rebased together. A stale write reports a conflict instead of silently replacing server data; reload the saved record and review the changes.

A submitted record becomes read-only. Detail explicitly says **Application recorded** and assessment unavailable. Its history includes creation/submission and, after withdrawal, the owner's reason. Withdrawal closes a DRAFT or SUBMITTED record. It preserves history and submitted inputs.

## Data contract

The server uses strict request schemas and rejects undeclared fields. A client cannot set an owner, application reference, revision, submission snapshot, decision or status through a draft body. Omitting a PATCH field preserves its value; explicit `null` clears a nullable draft/profile field. An empty PATCH body is rejected. The shared applicant profile and each loan have separate revisions.

| Input | Implemented rule |
| --- | --- |
| Birth date | Real ISO `YYYY-MM-DD`; age 18–75 using the current UTC date, rechecked on submission. |
| Employment | `SALARIED`, `SELF_EMPLOYED`, `STUDENT`, `UNEMPLOYED` or `RETIRED`; employment months integer 0–1200. |
| Synthetic phone | `SYN-PHONE-` followed by uppercase letters/digits/hyphens; maximum 20 characters overall. |
| Synthetic address | `SYN-ADDR-` with the same suffix alphabet; maximum 100 characters overall. |
| Synthetic KYC | `SYN-KYC-` with the same suffix alphabet; maximum 100 characters overall. |
| Money | JSON decimal **strings**, nonnegative, at most 16 integer digits and 2 fractional digits; responses use fixed 2-place strings. |
| Requested amount | INR 10,000–5,000,000 inclusive, also within the selected product's amount bounds. |
| Tenure | Integer 6–360 months inclusive, also within the selected product's tenure bounds. |
| Declared score | Integer 300–900; not a verified bureau result. A score below a product's minimum is still valid declared input, to be evaluated later. |
| Purpose/withdrawal reason | Nonempty normalized text without control characters, maximum 255 characters. |

For example, `"60000.00"` is a valid money value. A JSON number `60000.00`, exponent string `"6e4"`, negative value, boolean, `NaN`, or extra decimal precision is rejected. Zero income/debt/expenses is valid input; completeness checks distinguish zero from a missing value. No Phase 5 endpoint turns zero income into an approval or rejection.

Use only synthetic details, such as `SYN-PHONE-DEMO1`, `SYN-ADDR-DEMO1` and `SYN-KYC-DEMO1`. Do not enter real phone numbers, addresses, identity documents or customer financial data. The UI renders money from its decimal string without routing large values through floating-point arithmetic.

## API operations and authorization

All routes below use `/api/v1`. JSON responses use `{data, request_id}`; safe errors use `{error: {code, message}, request_id}`. Authenticated loan/profile/product responses are `no-store`. Request IDs correlate history/audit/error handling without echoing submitted financial values in general audit details.

Protected actions recheck the live account and current permissions. Own profile/loan actions also require the **APPLICANT** role. Staff, QA and administrator role names do not imply access to applicant data. Another owner's loan identifier receives a non-disclosing 404. Product reads require `product:read`, independently of own-loan permissions.

| Method and route | Success | Permission / extra header |
| --- | --- | --- |
| `GET /products` | 200 current product page. | `product:read`. |
| `GET /products/{id}` | 200 current product; unavailable/not found returns 404. | `product:read`. |
| `GET /applicants/me` | 200 current own profile and ETag; absent profile has `id=null`, revision 0 without creating a row. | Applicant + `loan:read_own`. |
| `PATCH /applicants/me` | 200 saved profile and new ETag. | Applicant + `profile:manage_own`; `If-Match`. |
| `POST /loans` | 201 owned DRAFT, ETag and `Location`; accepts `{}` or optional `loan_product_id`. | Applicant + `loan:create`; `Idempotency-Key`. |
| `GET /loans` | 200 owned application page. | Applicant + `loan:read_own`. |
| `GET /loans/{id}` | 200 owned detail and ETag. | Applicant + `loan:read_own`. |
| `PATCH /loans/{id}` | 200 updated DRAFT and new ETag. | Applicant + `loan:update_own`; `If-Match`. |
| `POST /loans/{id}/validate` | 200 `{valid, errors:[{field, code, message}]}`; no state change. | Applicant + `loan:read_own`; bound CSRF. |
| `GET /loans/{id}/history` | 200 chronological owned status history. | Applicant + `loan:read_own`. |
| `POST /loans/{id}/submit` | 200 recorded SUBMITTED with frozen inputs and `assessment_available=false`. Body `{"accepted_demo_terms":true}`. | Applicant + `loan:submit_own`; `If-Match` and `Idempotency-Key`. |
| `POST /loans/{id}/withdraw` | 200 WITHDRAWN; body `{"reason":"Synthetic withdrawal"}`. | Applicant + `loan:withdraw_own`; `If-Match`. |

Every unsafe request also needs the existing trusted `Origin`, signed CSRF cookie/header equality and session binding. A POST validation operation still requires CSRF even though it does not advance application state. Use the browser client or the authenticated cookie/CSRF flow in the authentication guide; Swagger does not bypass those checks.

Product/application/history lists accept `page` (default 1, 1–1,000,000) and `page_size` (default 20, 1–100). Responses contain `items`, `total`, `page`, `page_size`. Applications additionally accept `status` and an application-reference substring `search` up to 100 characters. Filters remain inside the owner predicate. Applications sort newest first with a UUID tie-breaker; history sorts chronologically with a UUID tie-breaker. The UI shows ten applications per page and twenty history events per page.

## Revisions and safe retries

An ETag such as `"2"` represents a resource's current `row_version`. Copy that exact quoted integer into `If-Match` for profile/draft updates, submission and withdrawal. Weak tags, unquoted values, `*` and tag lists are rejected. A missing header returns 428 `revision_required`; a malformed header returns 422 `invalid_revision`; a stale revision returns 409 `revision_conflict`. An absent profile starts at revision 0; first persisted profile revision is 1. Do not reuse a loan ETag for its applicant profile.

Create and submit keys are 1–128 ASCII characters: the first must be alphanumeric; later characters may additionally contain `.`, `_`, `:`, `-`. Generate a unique key for each new logical operation and retain it until its outcome is known. The database uniqueness scope includes actor, operation and key; submission scope also includes the loan ID. Canonical request-body hashing treats the same validated input as the same request. Changed input under an existing scoped key returns 409 `idempotency_conflict`.

An authorized exact replay returns the originally stored payload, HTTP status and ETag, with `Idempotent-Replayed: true`. This replay is checked before the original submission's now-stale revision. A first execution reports `Idempotent-Replayed: false`. Current authentication, permission and ownership checks still run before returning cached data.

For example, a successful submission may return SUBMITTED and ETag `"4"`; withdrawal later advances the live record to WITHDRAWN and `"5"`. Replaying that original submit key still returns the original SUBMITTED payload and `"4"`. A fresh `GET /loans/{id}` returns WITHDRAWN and `"5"`. Use that fresh GET before a new mutable operation. Old replay payloads are records of the prior operation, not a claim about the latest resource state.

Idempotency results have no expiry that permits silent key reuse. If a create/submit response is lost, retry the same request with the same key. The UI retains uncertain submission key/revision in memory, disables changes and offers **Retry submission**. It does not automatically repeat arbitrary unsafe requests. After a reload, inspect the current application before attempting another operation.

Common additional failures are 401 `unauthenticated`, 403 `forbidden`/`csrf_rejected`, 404 `not_found`, 409 `invalid_transition`/`product_unavailable`, 422 `validation_error`/`incomplete_application`/`invalid_filter`, 400 `idempotency_key_required`, and 422 `invalid_idempotency_key`. A failed validation or revision check does not partially save a loan mutation. Existing authentication rate-limit and safe storage-unavailable behavior still apply.

## Persistence and transaction design

Revision `0003_loan_management` extends the accepted schema with `applicants.row_version`, `loan_applications.synthetic_kyc_reference`, `application_status_history.reason_text` and the seventeenth application table, `idempotency_requests`. It preserves prior records and revisions. See [migration history](../database/migration-history.md) for the current reviewed head and migration commands.

Each successful domain operation commits at the API boundary. Loan creation commits its draft, financial row, initial history, safe audit and idempotency response together. Submission commits its state/revision, terms timestamp, frozen input snapshot, history, safe audit and durable replay result together. Write operations lock the actor row before owned loan/profile work; product selections and submission obtain a shared row lock on the active product. The scoped unique constraint provides an additional idempotency invariant.

The submission snapshot freezes applicant identity/details, the exact product version/limits/rate, financial declarations, requested amount, tenure, purpose and synthetic evidence reference. Submitted detail uses those frozen applicant/product/financial inputs. Later shared profile edits or product lifecycle changes do not rewrite that historical response. Declared values remain unverified.

Withdrawal records `OWNER_WITHDRAWAL` plus the owner's reason in status history. General audit metadata records the coded reason and revision rather than copying free text or finances. Runtime roles receive SELECT/INSERT only on the idempotency table and retain SELECT/INSERT-only audit/history privileges. Administrative test cleanup uses the isolated test owner and tightly scoped generated fixtures; ordinary application users cannot rewrite replay/history records.

## Files to study

| File | Purpose |
| --- | --- |
| `backend/app/api/dependencies.py` | Shared request/session, authentication and bound CSRF dependencies used by account and loan routers. |
| `backend/app/api/loans.py` | Twelve loan/product/profile operations, transaction boundaries, quoted revisions, idempotency headers and response metadata. |
| `backend/app/schemas/loans.py` | Strict declared-data validation, decimal strings, synthetic references and forbidden extra fields. |
| `backend/app/services/loans.py` | Current permissions, ownership, locking, product availability, drafts, validation, snapshots, transitions, audit and replay. |
| `backend/app/models/loans.py` | Loan/profile/history/idempotency persistence models. |
| `backend/migrations/versions/0003_loan_management_revisioned_drafts.py` | Explicit schema additions, constraints, scoped grants and guarded test-only downgrade. |
| `frontend/src/services/loans.ts` | Typed API contracts, revision/key headers and exact decimal-string money display. |
| `frontend/src/pages/LoanPages.tsx` | Catalog, profile, list, new draft, five-step editor and detail/history/withdrawal pages. |
| `frontend/src/Portal.tsx` | Routes and navigation permissions. |
| `frontend/src/pages/WorkspacePages.tsx` | Overview's actual recent owned applications. |
| `backend/tests/test_loans.py` | PostgreSQL-backed application/API boundary checks. |
| `backend/tests/test_loan_boundaries.py` | Exact age, amount, tenure, score and NUMERIC capacity/zero cases through HTTP and persisted values. |
| `backend/tests/test_loan_concurrency.py` | Committed same-key create/submit races on separate PostgreSQL connections. |
| `qa/tests/auth/test_loans.py` | Independent live HTTP lifecycle/failure and runtime grant checks, without application imports. |
| `qa/tests/frontend/test_loan_pages.py` | Real desktop/mobile loan journeys and reconnect/shared-profile regression checks. |
| `qa/fixtures/loan_cleanup.py` | Identity-guarded removal of only generated QA users' loan child records. |
| `scripts/verify-phase5.ps1` | Repeatable integrated gate with Phase 5 report labels. |

For the exact cases executed, including concurrency/browser coverage, consult the verification record and report artifacts rather than assuming file presence proves a pass.

## Boundaries and next modules

The API implements `DRAFT -> SUBMITTED`, `DRAFT -> WITHDRAWN`, and `SUBMITTED -> WITHDRAWN`. Other model states are reserved for their later services. A submitted or withdrawn record cannot be edited through the draft endpoint. Phase 5 uses seeded current product reads; it does not expose a product administration/version-publication editor.

Financial calculations/EMI are Phase 6, document upload/mock KYC is Phase 7, and risk/decision execution is Phase 8. Downloadable summaries, decision explanations, staff assignment/review, loan notifications, graph/workflow/ML and deployment remain outside this delivery. Later evaluation must explicitly handle previously recorded SUBMITTED records; replaying an old Phase 5 key must never silently start a new decision side effect. Requirement rows remain scoped partial evidence until their remaining acceptance criteria are implemented and verified.
