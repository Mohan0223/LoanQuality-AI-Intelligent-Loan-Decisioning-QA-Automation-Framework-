# Phase 7: controlled synthetic documents and mock KYC

Updated **13 December 2026, Asia/Calcutta**. This guide describes the implemented contract, commands and source files. Actual executed outcomes belong in [the Phase 7 verification record](../testing/phase-7-verification.md); commands and test-file presence do not establish that a run passed.

An Applicant can generate an application-bound synthetic document, upload its unchanged bytes, download permitted private evidence and request a mock identity check. KYC has its own case/evidence revisions and durable verification history. It does not change the application's DRAFT/SUBMITTED/WITHDRAWN state, produce an eligibility decision or change `assessment_available=false`. [ADR 0004](../architecture/adr-0004-controlled-synthetic-kyc.md) defines the boundary; the earlier submission/calculation decisions remain in force.

## Start locally and verify

Use project-root PowerShell. The existing locked environments and project PostgreSQL cluster are reused. Phase 7 introduces revision `0004_synthetic_kyc`, Pillow 13.0.0 for rendering trusted synthetic images, and the already pinned HTTPX 0.29.0 as a runtime dependency. The backend runtime/development hash locks record the installable graph.

```powershell
Set-Location -LiteralPath 'D:/Automated Loan Decisioning QA Framework'
& './scripts/setup-local.ps1' -PythonExe 'D:/Anaconda/python.exe' -InstallDependencies
& './scripts/migrate-database.ps1' -Environment development
& './scripts/migrate-database.ps1' -Environment test
& './scripts/seed-data.ps1' -Environment development
& './scripts/seed-data.ps1' -Environment test
```

For ordinary restarts with current locks, omit `-InstallDependencies`. Setup generates only missing `DOCUMENT_ENCRYPTION_KEY` and `TEST_DOCUMENT_ENCRYPTION_KEY` values, independently of JWT/mail keys and of each other. Existing keys, credentials, database data and reference catalogs are preserved. Do not replace a document key to fix an upload error: historical encrypted bytes and template signatures depend on it. Keys remain in ignored private local configuration and are never entered in browser forms.

Start these in **separate** project-root terminals:

```powershell
& './scripts/start-backend.ps1'
```

```powershell
& './scripts/start-frontend.ps1'
```

Open http://127.0.0.1:5173 and http://127.0.0.1:8000/api/v1/docs while the services run. Register and verify a synthetic account through the private local email capture, then sign in. There is no default account or password. [The authentication guide](../authentication/phase-3-authentication.md) explains local account setup.

To execute the current gate, keep PostgreSQL running and ports 5173/8001 free:

```powershell
& './scripts/verify-phase7.ps1'
```

The verifier builds the frontend, checks Python dependencies/lint/format/types, runs backend tests, checks both migration heads/drift and runs independent SQL, live HTTP and Edge browser suites. Its wrappers own the test API/Vite processes and stop them afterward. Reports use `phase7-*` names, preserving earlier-phase artifacts. Ordinary verification performs no schema reset. Stop foreground development apps with Ctrl+C; `scripts/stop-local-database.ps1` stops only the project cluster while preserving its data.

## Use the synthetic document workspace

Open an owned application and select **Manage synthetic documents**. The same link is available in the editor's Synthetic KYC step; save the draft before leaving it. The route is `/applications/{id}/kyc`. It requires an Applicant account with the current own-resource KYC permission. The API independently checks account status, permission and application ownership.

The page shows **Synthetic KYC**, current KYC status, the unchanged application state, case/evidence revisions, required/missing categories and any current verification. To upload:

1. Choose **Document category** and **File format**.
2. Use the same **Synthetic identity reference** for the application's evidence. It must be a bounded `SYN-ID-` reference containing uppercase letters, digits and hyphens. A real government identifier is not accepted as metadata.
3. Set **Document expires on**. The default is a future date supplied by the server.
4. Select **Download synthetic template**. Save the generated file without editing, re-encoding or changing its contents.
5. Choose that file in **Generated synthetic document**, then select **Upload document**.

Repeat for the required categories shown by the selected/frozen product. The seeded catalog requires synthetic identity, address proof and income proof. Optional categories are mock PAN-format and employment proof. Changing metadata clears the selected file because a file generated for different details cannot match the new request.

Select **Run mock verification** to request a service-controlled check. **Retry verification** starts a new operation only when the current case is eligible after a technical failure or expired claim. **Reload case** reads current stored state. The page has no scenario/outcome selector. A VERIFIED label refers only to the mock check of controlled synthetic evidence, not a real identity verification or lending decision.

Current documents have private **Download synthetic identity**, **Download address proof**, **Download income proof** and equivalent category controls. Expired or removed content cannot be downloaded. Document and verification history are paginated; provider attempts show coded results/status/timing rather than raw responses. No document is embedded in an image/PDF preview or exposed through a public file URL.

## Controlled file contract

Accepted formats are PDF, PNG and JPEG, but **only unchanged server-generated templates are supported**. This is not an arbitrary PDF/image upload facility, general parser or malware scanner. A document binds application UUID, category, synthetic reference, expiry date, format and `TEMPLATE-V1` using a purpose-bound HMAC. The server regenerates the expected bytes and compares them exactly after checking MIME, extension and signature. Another application's template, changed metadata, modified content, a forged signature or an ordinary PDF/image fails validation.

The PDF generator emits a finite, uncompressed, one-page grammar without scripts, actions, forms or attachments. Pillow draws trusted fixed-size synthetic images. Untrusted uploaded PDF/image bytes are not parsed or rendered. Templates visibly say **SYNTHETIC QA DOCUMENT - NOT IDENTITY EVIDENCE**. Do not upload real Aadhaar/PAN documents, actual identity scans, bank credentials or other personal evidence.

The initial limit is **5 MiB = 5,242,880 bytes per file**, configurable through `KYC_MAX_FILE_BYTES` within the implementation's bounded range. There are initially at most **20 recorded documents per application**, including replaced versions. Only the latest version in each category is current. Empty/rejected uploads create no content row; a new upload does not rewrite an older document.

Header filenames must be bounded, `SYN-`-prefixed ASCII basenames with an allowed extension. Path separators, traversal, drive/alternate-stream colons, control characters and invalid executable/type combinations are rejected. The download name is generated from a server UUID rather than using a caller-supplied path/name.

The route reads a **raw binary body**, not multipart/base64 JSON. Authentication, bound CSRF and ownership checks finish before consuming the stream. Content-Length permits an early oversized rejection, but actual streamed bytes enforce the limit even if that header is absent or inaccurate. A finite upload timeout also applies. This avoids relying on multipart field-size settings to limit file bytes.

Accepted bytes are Fernet-encrypted in private PostgreSQL **BYTEA**, not written to a public directory or a local uploads folder. Metadata keeps the plaintext SHA-256, actual size, category, reference, expiry and version. Downloads authorize the exact application/document pair, check availability/expiry, decrypt and verify the hash, then return an attachment with no-store/nosniff. A database rollback leaves no orphan filesystem object.

## API operations and request headers

All routes below start with `/api/v1/kyc`. They require current Applicant/own-resource authorization. Every POST also requires trusted `Origin`, signed CSRF cookie/header equality and session binding.

| Method | Route | Implemented behavior |
| --- | --- | --- |
| GET | `/{application_id}/status` | Current case, effective/recorded status, evidence, required/missing categories, capabilities and limits. Absent case is a non-persisted revision-0 view. |
| GET | `/{application_id}/templates/{document_type}` | Private generated attachment for the requested synthetic metadata/format. |
| POST | `/{application_id}/documents` | Raw binary upload with metadata query values, quoted case revision and idempotency key; 201 on success. |
| GET | `/{application_id}/documents` | Paginated recorded document metadata, including replaced versions. |
| GET | `/{application_id}/documents/{document_id}` | Authorized private attachment when valid and available. |
| POST | `/{application_id}/verify` | Empty object body; request a synchronous service-controlled mock check. |
| POST | `/{application_id}/retry` | Empty object body; explicit eligible new-key recovery/retry. |
| GET | `/{application_id}/verifications` | Paginated verification operations and their bounded attempt history. |

Template generation requires query `synthetic_identity_reference`, `expires_on` in ISO `YYYY-MM-DD` and `format=pdf|png|jpeg`; document type is in its path. Upload requires those same query fields plus `document_type`. Its headers include:

```text
Content-Type: application/pdf                 # or image/png, image/jpeg
X-File-Name: SYN-generated-example.pdf
If-Match: "0"                                 # copy the current KYC case ETag
Idempotency-Key: a-stable-unique-operation-key
X-CSRF-Token: <current bound token>
Origin: http://127.0.0.1:5173
```

The body is the file bytes. This illustration is a request contract, not a runnable command containing a real cookie/token. Use the portal or the authenticated cookie/CSRF flow; Swagger does not bypass authorization.

Document/verification lists use `page=1`, `page_size=20` by default, with maximum page size 100 and stable version/revision ordering. JSON responses use the existing `{data, request_id}` envelope. Downloads use declared binary media types and a safe attachment filename. Allowed-origin CORS exposes Content-Disposition as well as ETag, Idempotent-Replayed, Location and request/rate metadata. The browser creates only a temporary object URL for a successful authorized download and revokes it; it stores no permanent public URL.

## Case revisions, replay and uncertain responses

The **KYC case revision is separate from the loan revision**. Copy the quoted KYC status ETag into If-Match for upload/check/retry. A new case starts at revision 0 without a GET-side insert. Accepted uploads advance both case/evidence versions; verification changes advance the case revision while retaining the pinned evidence version. Missing/malformed/stale revisions return the existing safe revision errors; reload the case before a new operation.

Each upload/check/retry needs a unique logical-operation Idempotency-Key. Exact authorized retries use the same key, body/bytes, metadata and original revision and return the original stored result/revision with `Idempotent-Replayed: true`. Changed logical input under an existing scoped key conflicts. Authentication and ownership are checked before replay. A historical response can be older than the live case; GET status supplies current state.

Upload retains its original **201** through the existing scoped ledger. Verification retains original **200 or 503** in its operation record. Normal typed verification outcomes return 200, including FAILED, EXPIRED or MANUAL_REVIEW. A provider technical failure returns 503 with `kyc_provider_unavailable` and a committed SERVICE_UNAVAILABLE result. Replaying that key returns the original 503 without calling the provider again; **Retry verification** uses a new key for eligible recovery. An active duplicate returns 409 `verification_in_progress`, not another provider call or an implied background worker.

The UI keeps an uncertain upload's selected file, metadata, key and case revision in memory and offers **Retry upload**. An uncertain check similarly offers **Retry same verification request**. A confirmed provider-unavailable result reloads status and permits the distinct eligible retry action. Reloading the document/page discards in-memory retry references, so inspect current evidence/history before creating another operation. Unsafe requests are not silently replayed after an ambiguous response.

Common errors include 401 unauthenticated, 403 forbidden/CSRF rejection, non-disclosing 404 for other owners' resources, 409 revision/idempotency/state conflicts, 400 empty/invalid uploads, 408 upload timeout, 413 too large, 415 unsupported/mismatched type, 422 metadata/filename/template errors, 410 expired/unavailable content and 503 provider/private-storage unavailability. Error messages do not echo file bytes, keys or raw provider responses.

## KYC states, expiry and provider behavior

KYC states are NOT_SUBMITTED, PENDING, VERIFIED, FAILED, EXPIRED, MANUAL_REVIEW and SERVICE_UNAVAILABLE. Upload creates a new evidence version and invalidates the prior current verification. Historical completed results remain queryable; GET may report effective EXPIRED without rewriting an older recorded result. An expiry is valid through the named **UTC date**, and becomes expired the following day. Metadata dates are bounded to ten years before/after the current UTC date.

Required categories come from the selected/frozen product. Missing documents yield a review indication. Expired evidence yields EXPIRED. Conflicting current synthetic identity references yield FAILED with an evidence-mismatch reason. A failed verification is not proof of fraud, and a MANUAL_REVIEW indication creates no assigned staff task or override permission.

The service first locks actor/loan/case, checks revision and pins document IDs, hashes and metadata in a PENDING claim with a fence token and finite lease. It commits and releases those locks before invoking the provider. Each sanitized provider attempt is committed separately with correlation ID, number, coded outcome, HTTP status and duration. Finalization reacquires locks and checks current authorization, application state, evidence version, active claim, lease and expiry. A stale document set, withdrawn application, revoked account/grant or recovered old claim cannot publish VERIFIED.

If a process stops after claiming, the operation remains visible. After its lease expires, explicit new-key retry records recovery and fences the old operation. There is no periodic worker or 202 promise. The default lease is 30 seconds; timeout/attempt bounds are much shorter. A provider response arriving after expiry does not establish verification.

Only a valid successful identity check can acquire the atomic synthetic-identity claim. The first owner claims a normalized synthetic reference; another owner using that reference receives DUPLICATE_SYNTHETIC_IDENTITY/MANUAL_REVIEW without disclosure of the first owner's details. Same-owner reuse remains permitted. A uniqueness constraint arbitrates concurrent claims rather than relying on a race-prone earlier lookup.

`DEMO-PROVIDERS-1` implements strict mock identity, credit, income, fraud and notification response contracts. KYC currently invokes **identity only**. Credit/income defaults are operator-controlled fixture facts, not applicant declarations relabeled as verified. Their assessment composition is later work. A mock notification acknowledgement is separate from the existing encrypted local email outbox/capture implementation.

The HTTPX mock transport performs no real third-party financial call. Controlled modes cover valid success/FAILED/review, HTTP 400/401/403/404/429/500/503, timeout/slow response, malformed/missing/wrong/partial/schema-changed responses and transient recovery. Retry is limited to timeout/429/500/503, with at most three attempts, bounded timeout and capped exponential backoff/jitter/Retry-After. Permanent HTTP and contract failures stop without blind retry. The stable opaque provider idempotency reference derives from the globally unique verification operation and correlation IDs link attempts to that request.

Technical failures retain SERVICE_UNAVAILABLE and no fabricated facts; they are never converted into proof of fraud or automatic loan rejection. In development, the service uses its controlled default. Isolated test-owner-written controls may select scenarios for a specific test application; test runtime can read but cannot change those controls. Development runtime has no control-table grant and ignores test controls. No applicant endpoint, request field, filename/reference convention or UI picker selects an outcome.

## Configuration and retention

The existing `.env.example` documents defaults. Runtime settings use the `KYC_` prefix; document keys use the independent environment-specific names described above.

| Setting | Initial value / supported range |
| --- | --- |
| `KYC_MAX_FILE_BYTES` | 5,242,880; 1,024 through 10,485,760. |
| `KYC_MAX_DOCUMENTS_PER_APPLICATION` | 20; 5–50 recorded documents. |
| `KYC_UPLOAD_TIMEOUT_SECONDS` | 10; 1–30 seconds. |
| `KYC_PROVIDER_TIMEOUT_SECONDS` | 0.1; 0.01–1 second per attempt. |
| `KYC_PROVIDER_MAX_ATTEMPTS` | 3; 1–3. |
| `KYC_PROVIDER_BACKOFF_SECONDS` | 0.01; 0–0.1, with bounded retry waits. |
| `KYC_VERIFICATION_LEASE_SECONDS` | 30; 10–300 seconds. |
| `KYC_RETENTION_DAYS` | 30; 1–365. |

Retention is an explicit maintenance command using the selected environment's **owner/migrator credentials**, with configured/live database identity guards. It is dry-run by default. From the project root:

```powershell
Push-Location './backend'
try {
    & './.venv/Scripts/python.exe' -m app.db.kyc_retention --environment test
} finally { Pop-Location }
```

Review the returned candidate IDs/reason codes. To purge eligible encrypted bytes deliberately:

```powershell
Push-Location './backend'
try {
    & './.venv/Scripts/python.exe' -m app.db.kyc_retention --environment test --apply
} finally { Pop-Location }
```

Use `--environment development` only for an intentional development maintenance run. The apply command permanently removes eligible encrypted content; it retains metadata, hashes, document/result history and a redacted audit event. It performs no table/schema reset or filesystem deletion.

A batch processes at most 100 candidates. Expired content is eligible when expiry is earlier than UTC today minus the configured retention days. Old superseded content can also be eligible after the age threshold if no VERIFIED result retains it. PENDING verification references are skipped. Unexpired superseded evidence referenced by a verified result is preserved. Apply takes the same loan lock and rechecks eligibility before purging, closing the claim/cleanup race. Expired bytes are unavailable for download even before eventual retention purge.

Runtime roles cannot update/delete document, attempt or identity-claim records. Completed verification updates are blocked by a database trigger; bounded pending/current-case updates support the service flow. Maintenance/guarded test cleanup uses owner privileges. There is no applicant delete/purge endpoint and no public file folder to clean manually.

## Files to study

| File | Purpose |
| --- | --- |
| `backend/app/core/kyc_config.py` | Environment-specific document key and bounded KYC settings. |
| `scripts/auth_secrets.py` | Add missing document/auth keys while preserving existing private values. |
| `backend/app/schemas/kyc.py` | Synthetic categories/reference/date/format and empty check requests; outcome fields forbidden. |
| `backend/app/services/kyc_io.py` | Signed deterministic PDF/PNG/JPEG templates, filename/type checks and exact byte validation. |
| `backend/app/services/mock_providers.py` | Strict five-provider contracts, controlled HTTP simulation, bounded retries and sanitized attempts. |
| `backend/app/services/kyc.py` | Authorization, case/document versions, encryption, claim/finalization, replay, expiry and duplicate claims. |
| `backend/app/api/kyc.py` | Eight operations, authentication-before-streaming, raw body limits and private attachments. |
| `backend/app/models/kyc.py` | Six KYC/control tables and persistence constraints. |
| `backend/migrations/versions/0004_synthetic_kyc.py` | Explicit schema, grants and completed-result protection; historical migrations remain unchanged. |
| `backend/app/db/kyc_retention.py` | Guarded dry-run/apply retention of encrypted bytes, with provenance retained. |
| `backend/requirements.in`, `requirements.txt`, `requirements-dev.txt` | Runtime inputs and hashed backend lock graphs, including Pillow/HTTPX. |
| `frontend/src/services/kyc.ts` | Typed status/template/upload/download/check/history requests. |
| `frontend/src/services/api.ts` | Safe binary GET recovery, bounded error decoding and temporary attachment downloads. |
| `frontend/src/pages/KycPage.tsx` | Case/status, generated-file workflow, explicit retries, current evidence and paginated history. |
| `frontend/src/Portal.tsx`, `pages/AuthPages.tsx`, `pages/LoanPages.tsx` | Scoped route/return-path/entry-link integration. |
| `backend/tests/test_kyc_io.py`, `test_mock_providers.py` | Template/content constraints and controlled provider contract/retry cases. |
| `backend/tests/test_kyc_domain.py`, `test_kyc_retention.py` | Persistent service/fencing/retention behavior. |
| `qa/fixtures/kyc.py`, `qa/tests/auth/test_kyc.py` | Independent URL/SQL-configured synthetic HTTP helpers/checks without backend imports. |
| `qa/tests/frontend/test_kyc_pages.py` | Real generated-file, private-download, expiry, provider recovery and stale/read-outage browser regressions. |
| `scripts/verify-phase7.ps1` | Integrated current gate with Phase 7 report names. |

The [OWASP file-upload guidance](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) explains why MIME/signature checks alone are insufficient and why filenames/access/storage need independent controls. Pillow's [image API documentation](https://pillow.readthedocs.io/en/stable/reference/Image.html) describes the trusted image generation used here. Exact acceptance, encryption, retention and verification rules in this guide are the project's educational implementation choices, not a claim of general document safety or real KYC compliance.

## Remaining boundaries

Assigned staff review/resolution, credit/income/fraud assessment composition, decisioning and policy outcomes remain later modules. A circuit breaker, asynchronous callback protocol, real financial providers, real identities, arbitrary uploads/malware scanning and operational-scale retention are not claimed. Preserve the exact verification/evidence version when later decision execution consumes KYC, and preserve earlier loan calculation/submission/idempotency history. Consult the verification record for checks actually executed and their limits.
