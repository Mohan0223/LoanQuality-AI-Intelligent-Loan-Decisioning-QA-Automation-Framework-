# ADR 0004: controlled synthetic evidence and fenced mock verification

Date: **7 December 2026, Asia/Calcutta**. Status: Phase 7 implementation decision. [ADR 0002](adr-0002-phased-loan-submission.md) and [ADR 0003](adr-0003-versioned-financial-calculations.md) retain the submission/calculation boundary. KYC does not execute underwriting or change a loan's state.

## Controlled uploads and private content

The app generates clearly labeled synthetic PDF, PNG and JPEG templates, bound to application UUID, category, synthetic identity reference, expiry date, format and template version. They include a purpose-bound HMAC using the private document key. Upload accepts only byte-identical regenerated templates for those exact inputs. Arbitrary documents, even ordinary PDFs/images with plausible signatures, are outside the accepted contract. This prevents the demo from accepting ordinary identity documents and avoids parsing or rendering untrusted PDF/image content.

PDF generation emits a finite, uncompressed, one-page grammar without actions, forms or attachments. Pillow renders trusted bounded synthetic images. File MIME, extension and signature are checked together, then exact canonical contents are checked. Signature/MIME alone are insufficient, as explained by the [OWASP upload guidance](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html). This is deliberately a controlled-template validator, not a general PDF parser, antivirus service or promise that arbitrary content is safe.

The upload route takes a raw binary body and bounded metadata query parameters, not multipart form parsing. Authentication, bound CSRF and resource ownership finish before the route reads the stream. Content-Length supplies an early rejection only; actual streamed bytes enforce the configured limit, initially **5 MiB (5,242,880 bytes)**. The body has a configured finite read timeout. Empty, corrupted, oversized and mismatched documents fail without a content row. Header filenames must be bounded synthetic ASCII basenames; traversal, separators, alternate streams and invalid executable/MIME combinations are rejected.

A generated UUID attachment name replaces the original upload name. Accepted content is Fernet-encrypted in private PostgreSQL BYTEA, outside public web storage. Development/test document keys are independent of mail/JWT keys and each other; setup generates only missing keys and never rotates existing ones. No filesystem object is created, so a database rollback leaves no orphan file. Metadata retains the plaintext SHA-256, actual byte size, category, synthetic reference, expiry and template format. Authorised downloads decrypt only the scoped document, check validity/availability and return an attachment with no-store/nosniff. There is no public mount or inline preview.

The categories are SYNTHETIC_IDENTITY, MOCK_PAN, ADDRESS_PROOF, INCOME_PROOF and EMPLOYMENT_PROOF. References must start SYN-ID- and contain only the bounded uppercase/digit/hyphen alphabet. An expiry date remains valid through that UTC date; it is expired the following day. Current effective EXPIRED can be derived at read time without rewriting an older recorded verification.

## Case versions and durable operations

KYC has its own per-application case revision and evidence version. Each accepted upload creates an immutable document version, supersedes the previous category's current document and invalidates the current verification. The existing application remains DRAFT, SUBMITTED or WITHDRAWN, with assessment unavailable. Changes are allowed only for owned DRAFT/SUBMITTED applications; historical authorised reads remain available after withdrawal.

Upload/check/retry use the KYC case ETag in If-Match, independent of the loan revision. Uploads and verification operations require stable idempotency keys. Exact retries recheck live authorization/ownership and return the original committed result/revision. A changed logical request conflicts. A historical result may precede the current case state; read status before a new mutation.

Upload's successful 201 response uses the existing actor/scoped idempotency ledger. Verification has a separate durable operation record capable of retaining original 200 or 503 results. A technical-failure replay returns its original 503 and does not call the provider again. Explicit eligible retry creates a new operation/key. Concurrent active duplicate requests return a safe conflict rather than issuing another provider call. No 202 response or background worker is implied.

## Claim, provider and finalization phases

The request first locks actor, loan and KYC case, checks the case revision, pins document IDs/hashes/metadata and commits a PENDING claim with an expiring lease and fence token. It releases those locks before the bounded provider operation. Each sanitized attempt is committed separately, including correlation ID, attempt number, coded outcome, HTTP status and duration. The provider idempotency reference derives from the globally unique verification operation, so client keys reused across different applications cannot collide.

Finalization reacquires the established locks and rechecks authorization, application state, evidence version, active claim, lease and document expiry. A reply from an old document set, an abandoned/recovered claim, a withdrawn application or revoked authorization cannot publish VERIFIED. A crash leaves a visible pending claim; after its lease expires, recovery is an explicit new-key retry that fences the old operation. This request flow does not rely on a periodic recovery worker.

Required documents come from the selected/frozen product. Missing documents produce a review indication; expired evidence is EXPIRED; conflicting current identity references are FAILED with an evidence-mismatch reason. A valid provider FAILED/MANUAL_REVIEW result is a typed business response, distinct from transport/HTTP/schema failure. No failed check is proof of fraud, and a review indication creates no staff assignment or override permission.

Only a successful identity check may acquire the atomic synthetic-identity claim. Its unique reference permits the first owner to claim it; another owner presenting that reference receives a DUPLICATE_SYNTHETIC_IDENTITY review indication without another owner's details. Same-owner reuse remains allowed. PostgreSQL uniqueness, not an earlier advisory existence check, arbitrates concurrent claims.

## Provider contracts and isolated controls

`DEMO-PROVIDERS-1` supplies typed mock interfaces for identity, credit, income, fraud and notification responses. Credit/income defaults are controlled fixture values, not applicant declarations relabeled as verified facts. Phase 7 KYC invokes the identity adapter; the other financial adapters are interfaces for later assessment composition. The notification adapter's synthetic acknowledgement is distinct from the existing encrypted email outbox/capture implementation.

The HTTPX mock transport simulates valid responses, typed FAILED/review, HTTP 400/401/403/404/429/500/503, timeout/slow response, malformed JSON, missing/wrong/partial/schema-changed fields and transient recovery. Bounded eligible retries apply only to timeout/429/500/503 with stable operation identity and capped exponential backoff/jitter. Non-transient HTTP and contract failures are not blindly retried. Technical failures retain SERVICE_UNAVAILABLE with no fabricated verification facts; the request returns durable 503. A circuit breaker and asynchronous callback protocol are not claimed in this phase.

Applicants cannot submit outcome/scenario/verified-fact fields. In development the adapter uses its controlled default. Isolated test scenarios are selected only through owner-written rows keyed to a test application; the test runtime can SELECT but cannot change them. Development runtime has no control-table grant and its service ignores test controls. There is no application endpoint or browser scenario selector. Identifiers and filenames do not secretly select provider outcomes.

## Retention and permissions

The six new tables hold cases, encrypted documents, verification operations, provider attempts, unique identity claims and isolated mock controls. Runtime document/attempt/claim privileges are SELECT/INSERT only. Completed verification updates are blocked by a database trigger; test-owner scoped fixture deletion is still possible. Current cases and pending operational records have bounded update privileges. No new staff underwriting authority is implied.

Retention is an explicit guarded maintenance command, dry-run by default. It purges encrypted bytes, not provenance: expired content after the configured grace period, or old superseded content not retained by a verified result. PENDING claim references are skipped. The maintenance process takes the same loan lock before rechecking eligibility, records a redacted audit event, and keeps metadata/hashes/history. No public file/path deletion or schema reset is involved. Retention policy defaults to 30 days and processes at most 100 candidates per run.

Later decision execution must pin the exact KYC verification/evidence version rather than recalculate old submission results. Assigned staff review, full provider recovery orchestration, production malware/content scanning, real identities, callbacks/circuit breaking and operational-scale retention remain separate work. Execution results belong in the Phase 7 verification record; these design decisions are not test evidence.
