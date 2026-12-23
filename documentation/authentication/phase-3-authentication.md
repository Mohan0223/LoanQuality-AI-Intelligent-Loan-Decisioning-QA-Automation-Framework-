# Phase 3: authentication and account APIs

Phase 3 baseline **30 November 2026, Asia/Calcutta**; frontend cross-reference updated **2 December 2026**. This phase implements account registration, local verification/recovery mail, cookie sessions, password changes, protected profiles and administrator account controls. The [Phase 4 portal](../frontend/phase-4-design-system.md) now provides the account interface. Loan submissions, decisioning and later review permissions remain future work.

Both project databases have revision **0002_authentication** applied, with clean model drift checks. Final suite results belong in [the Phase 3 verification record](../testing/phase-3-verification.md); this guide does not supply assumed test totals.

## How the pieces work

A password **hash** is a one-way value used to check a password without storing its original text. Argon2id uses a fresh random salt, 19 MiB memory, two iterations and one parallel lane. Passwords must contain 12 to 128 characters and their confirmation must match. Emails are validated and normalized to lowercase; full names are normalized, trimmed and checked for control characters. Public request schemas reject extra fields, including attempted role assignments.

A **session family** is the server-side record shared by an access credential and its rotating refresh credentials. The access JWT lasts 15 minutes by default and has a fixed HS256 algorithm, issuer, audience, purpose, subject, session ID, security version and time claims. Every protected request also checks the database account and session, then reads current roles and permissions. A signed JWT alone does not keep a disabled or revoked session usable.

```mermaid
sequenceDiagram
    participant Client
    participant API
    participant DB as PostgreSQL
    participant Mail as Private local mailbox
    Client->>API: GET auth/csrf
    API-->>Client: Signed CSRF cookie and matching response value
    Client->>API: Register with trusted Origin and CSRF header
    API->>DB: Commit user, Applicant role, token digest, encrypted outbox, audit
    API->>Mail: Deliver .eml after commit
    API->>DB: Mark notification sent and clear encrypted payload
    API-->>Client: 201 account reference
    Client->>API: Verify email with captured token
    API->>DB: Consume token and mark email verified
    Client->>API: Login with password and CSRF protection
    API->>DB: Commit session and refresh digest
    API-->>Client: HttpOnly access/refresh cookies and new CSRF cookie
```

A **transaction** makes related database changes succeed or fail together. Registration saves the account, role, recovery-token digest, encrypted notification and audit event in one transaction. The API commits before returning success and before attempting local mail delivery. A file-write failure leaves the account and its retryable notification intact. The dispatcher claims work in a short transaction, writes outside it, and acknowledges that same claim in a second transaction. Login failures, rate-limit counters and refresh replay revocation have explicit commit behavior so returning an error cannot undo their security effects.

## Cookies, CSRF and credential lifecycle

| Cookie | Path | Purpose and flags |
| --- | --- | --- |
| `lqa_access` | `/api/v1` | Access JWT; HttpOnly, SameSite=Lax; default 15-minute browser lifetime. |
| `lqa_refresh` | `/api/v1/auth` | Random opaque refresh credential; HttpOnly, SameSite=Lax. |
| `lqa_csrf` | `/api/v1` | Signed CSRF credential; readable by the client, SameSite=Lax. It contains a random nonce and, after login, the session binding. |

All cookies use `Secure=false` for this loopback HTTP setup. No access or refresh credential is returned in JSON or stored in browser localStorage by this implementation. Authentication/account responses include `Cache-Control: no-store` and `Pragma: no-cache`.

Before an unsafe request, call `GET /api/v1/auth/csrf`, retain its cookie and send the returned `data.csrf_token` unchanged in `X-CSRF-Token`. The header must match the complete signed cookie, rather than an extracted nonce. POST, PATCH and PUT account operations require an explicitly trusted `Origin`, including public registration, login and recovery. Configured frontend origins are trusted; the local API origin is also trusted for same-origin requests. Use one hostname consistently because `localhost` and `127.0.0.1` have separate cookie stores.

Login and refresh replace the CSRF credential. Protected mutations require its session binding and current nonce digest to match. `GET auth/csrf` reuses an intact credential; if a live session has lost its bound CSRF cookie, it returns a pre-login credential with `requires_reauthentication=true`. Sign in again in that case. A GET does not silently change a live session's CSRF digest.

Refresh consumes the old credential and issues a new random credential and CSRF nonce. Only SHA-256 digests of refresh and account tokens are stored in their token tables. Reusing a consumed refresh credential revokes its entire session family, including the latest access credential. The default family deadline is seven days from login; refreshing does not extend the database deadline even though browser cookie Max-Age is reset.

Email verification credentials expire after 60 minutes; reset credentials after 15 minutes. They are single-use, purpose-specific and bound to the account security version. Resending a credential supersedes its earlier unused credentials. Logout revokes the current family and clears matching cookie paths. Password reset/change revokes every session and account token and increments the account security version. A real administrator status or role change does the same for its target account. A no-op status/role request does not rotate the security version.

Five base roles are seeded: Applicant, Loan Officer, Risk Analyst, Administrator and QA Engineer. Registration assigns only Applicant. Administrator listing/status actions require `user:manage`; role assignment requires `role:manage` as well as Administrator membership. Users can read their own account and update their own full name when permitted by `profile:manage_own`. Looking up another user's account without administrator permission returns 404. No base role receives `decision:override`.

## Private local email and retry handling

The provider is a **simulated local file mailbox**. It sends no SMTP message and contacts no external email service. Development capture is `.local/mail/development/`; isolated QA capture is `.local/mail/test/`. Each file is named with its notification UUID and contains a MIME message with `Purpose:`, `Token:` and `Expires:` lines. Open the appropriate `.eml` in a local editor to use the synthetic verification/reset token. Keep these ignored files private; do not print their bodies into terminal logs or copy them into test reports.

Before delivery, the outbox holds a Fernet-encrypted payload, recipient, delivery state and retry metadata. Account-token tables hold digests. Successful delivery clears the encrypted outbox payload, while the captured local `.eml` remains available for the local workflow. Retrying a notification uses its existing filename, which avoids creating duplicate capture files after an interrupted acknowledgement.

The dispatcher uses a 60-second claim lease and a maximum of five delivery attempts. Retry delay starts at 30 seconds and doubles, with an upper bound of one hour. Transient file failures leave a pending encrypted payload and a fixed `DELIVERY_FAILED` code. Invalid or expired payloads become failed and are cleared. Superseded pending notifications are also cancelled and cleared. There is no background worker in this phase; API-created notifications get an immediate attempt, and the CLI handles later retries.

From the project root, inspect metadata or retry due work:

```powershell
Push-Location -LiteralPath '.\backend'
try {
    & '.\.venv\Scripts\python.exe' -m app.services.mail_cli --environment development list --limit 20
    & '.\.venv\Scripts\python.exe' -m app.services.mail_cli --environment development retry --limit 20
} finally { Pop-Location }
```

`retry --force` bypasses the next-attempt time for pending work; it does not remove the five-attempt ceiling or revive superseded/terminal failures. `--environment test` selects only the isolated test runtime target and test encryption key. The CLI validates its configured host, port, database and runtime role, then checks actual connection identity. Metadata output contains IDs, template, status, attempts, due time and fixed error codes; it omits recipients, credentials and email bodies.

## Setup, migration and execution

Use PowerShell from the project root. This phase adds locked `argon2-cffi 25.1.0`, `PyJWT 2.15.1`, `cryptography 50.0.2` and `email-validator 2.4.0`. Install the updated locks when upgrading an earlier phase or preparing a fresh environment:

```powershell
Set-Location -LiteralPath 'D:\Automated Loan Decisioning QA Framework'
& '.\scripts\setup-local.ps1' -PythonExe 'D:\Anaconda\python.exe' -InstallDependencies
& '.\scripts\migrate-database.ps1' -Environment development
& '.\scripts\migrate-database.ps1' -Environment test
& '.\scripts\seed-data.ps1' -Environment development
& '.\scripts\seed-data.ps1' -Environment test
& '.\scripts\verify-phase3.ps1'
```

For ordinary restarts after dependencies are installed, omit `-InstallDependencies`. Setup preserves database credentials and appends missing authentication keys without rotating existing ones. Private `.env` and `.local/auth-secrets.json` contain separately generated `JWT_SECRET`, `MAIL_ENCRYPTION_KEY`, `TEST_JWT_SECRET` and `TEST_MAIL_ENCRYPTION_KEY`. JWT secrets need at least 48 characters; encryption keys must be valid Fernet keys. The application fails closed if its required authentication configuration is missing or invalid. Do not copy example placeholders over a working private configuration.

The Phase 3 verifier runs backend dependency/static/type/test checks, current revision and drift checks for both databases, independent SQL regression and authentication HTTP QA. Its runner owns a test API on `127.0.0.1:8001`, supplies an in-memory JWT/HMAC key for that run plus the separate test mail key through process environment, verifies `environment=test`, and stops that owned process afterward. This isolates repeated QA runs' rate buckets while preserving all stored keys and development limits. Starting the test server directly uses the persisted test key. Keep port 8001 free. Verification does not start the frontend or reset the schema. [Verification evidence](../testing/phase-3-verification.md) records the actual executed results and limitations.

Start the interactive development backend separately after verification:

```powershell
& '.\scripts\start-backend.ps1'
```

It listens on `http://127.0.0.1:8000`. Health readiness is `/health/ready`, generated documentation is `/api/v1/docs`, and OpenAPI is `/api/v1/openapi.json`. Swagger lists schemas; unsafe calls still require the cookie/header/Origin contract. A manual PowerShell client can acquire CSRF without displaying it:

```powershell
$webSession = New-Object Microsoft.PowerShell.Commands.WebRequestSession
$csrf = (Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/auth/csrf' -WebSession $webSession).data.csrf_token
$headers = @{ Origin = 'http://127.0.0.1:5173'; 'X-CSRF-Token' = $csrf }
```

Reuse that web session for requests and replace `$csrf`/the header after login or refresh. Avoid putting passwords or email tokens in saved shell commands. Request-body fields and success statuses are listed in [the implemented API inventory](../api/endpoints.md).

Stop a foreground development API with Ctrl+C before stopping its database. To stop only the project PostgreSQL instance while preserving its data:

```powershell
& '.\scripts\stop-local-database.ps1'
```

## Optional administrator bootstrap

Seeds create role/permission/product references and **no account or default password**. An authorized local operator can explicitly create a new administrator through an interactive terminal:

```powershell
Push-Location -LiteralPath '.\backend'
try {
    & '.\.venv\Scripts\python.exe' -m app.services.bootstrap_admin --environment development
} finally { Pop-Location }
```

The CLI prompts for email, full name, hidden password and confirmation, and privacy acceptance. It refuses noninteractive input and aborts if hidden password entry is unavailable. Email/name/password validation matches registration. It requires the seeded Administrator role, checks the selected runtime database and live identity, creates a new active verified account with an Argon2id hash, and records a redacted audit event. The local operator is responsible for controlling the supplied email address. An existing email is refused; no existing account is promoted or updated. This CLI is optional and has not been used to create a standing account as part of setup or verification. Its help/static checks are distinct from an executed account-creation test.

## Responses, limits and troubleshooting

Successful JSON uses `{data, request_id}`; handled errors use `{error: {code, message}, request_id}`. `X-Request-ID` matches the response ID. Logout and password reset/change return 204 with no JSON body. Validation errors omit submitted values, passwords and token details. Request logging records the route template, status, duration and request ID rather than bodies, query strings or credentials.

| Status/code | Meaning and recovery |
| --- | --- |
| 400 `invalid_token` | Account token is invalid, expired, used, superseded or for the wrong purpose. Request a new eligible verification/reset notification. |
| 401 `invalid_credentials` | Login is invalid, inactive or unverified; current-password checks can also return this code. Verify the account and use the correct password. |
| 401 `unauthenticated` | Access/refresh credential or its database session is invalid or revoked. Obtain CSRF and sign in again. |
| 403 `csrf_rejected` | Origin, matching signed cookie/header, or session binding failed. GET `auth/csrf`; follow `requires_reauthentication` and sign in again if needed. Check cookie hostname/path and update the header after refresh. |
| 403 `forbidden` | The current role/permission does not allow the requested action. Use an explicitly authorized account. |
| 404 `not_found` | Account is missing or outside the caller's permitted scope. |
| 409 `registration_unavailable` | Registration cannot create that normalized account. Use the existing account/recovery flow. |
| 422 `validation_error` | A body/path/query field violates the strict schema. Check field names, confirmation, lengths, privacy boolean, UUID and pagination. |
| 429 `rate_limited` | The action's database-backed limit is exceeded. Respect `Retry-After`; default window is 900 seconds. |
| 503 `reference_data_unavailable` | Required seeded roles are absent. Run the seed wrapper for the selected environment after migrating. |
| 503 `storage_unavailable` | The API cannot complete its database work. Start the project cluster and check migration status. Readiness uses `DATABASE_UNAVAILABLE`. |

Defaults allow five attempts per identity/action and 30 per IP/action in a 15-minute window. These counters include successful attempts; they are not merely failed-password counters. Password changes use a user-specific bucket. Bucket identifiers are HMAC values rather than raw email/IP text, and counters are shared through PostgreSQL. Recovery/resend requests use the same generic eligible-or-unknown success message; rate limiting remains active.

The provided server launchers disable Uvicorn proxy-header trust. Caller-supplied `X-Forwarded-For` cannot change the source-IP bucket in this direct loopback setup. Use the launchers rather than enabling proxy trust for arbitrary clients.

If startup reports missing keys, rerun setup while preserving `.env` and `.local`; do not delete working secrets. A missing Python package indicates the updated hashed lock has not been installed in the backend environment: rerun setup with `-InstallDependencies`. For database failures, use `migrate-database.ps1 -Environment development -Action current` and the test equivalent; both should report `0002_authentication`. Apply reviewed migrations rather than stamping a revision over missing tables. If local mail fails, fix capture-directory access and retry pending delivery metadata without changing account tokens or deleting database rows.

## Files, actions and purpose

Paths are project-relative. This table identifies the saved implementation; there is no separate source dump to paste.

| File | Action | Purpose |
| --- | --- | --- |
| `backend/app/core/auth_config.py`; `security.py` | Add | Validate private keys and bounded settings; Argon2, fixed-purpose JWT/CSRF, HMAC buckets and Fernet helpers. |
| `backend/app/schemas/auth.py` | Add | Strict account bodies, email/name normalization, password confirmation and safe serialization. |
| `backend/app/services/authentication/service.py`; `__init__.py` | Add | Account/session lifecycle, locking, rate limits, role/ownership checks and redacted audit events. |
| `backend/app/api/authentication.py` | Add | Sixteen cookie/CSRF/account operations, commit boundaries and response serialization. |
| `backend/app/main.py`; `backend/app/db/session.py` | Update | Wire injected session/mail/auth components, CORS, safe errors, no-store responses and session factory. |
| `backend/app/models/identity.py`; `authentication.py`; `__init__.py` | Update/add | Privacy acceptance, version-bound account tokens, rate counters and notification metadata. |
| `backend/migrations/versions/0002_authentication_account_security_and_delivery.py` | Add | Reviewed schema additions and runtime table grants; guarded isolated downgrade. |
| `backend/app/services/mailbox.py`; `mail_cli.py` | Add | Atomic private MIME capture, leased encrypted outbox delivery, safe metadata and retry CLI. |
| `backend/app/services/bootstrap_admin.py` | Add | Explicit interactive creation of a new administrator with runtime target guards. |
| `scripts/auth_secrets.py`; `scripts/bootstrap_local.py`; `.env.example` | Add/update | Preserve private configuration and generate distinct missing development/test keys. |
| `backend/requirements.in`; `requirements.txt`; `requirements-dev.txt` | Update | Version-pinned authentication dependencies and refreshed hashed locks. |
| `backend/tests/test_authentication.py`; `test_mailbox.py`; existing health tests | Add/update | Real PostgreSQL auth/mail checks and deterministic isolated auth configuration. |
| `backend/tests/test_security.py`; `test_auth_concurrency.py` | Add | Cryptographic/configuration contracts and independent-connection PostgreSQL concurrency checks. |
| `qa/tests/auth/test_lifecycle.py` | Add | Independent real-HTTP lifecycle/CSRF/RBAC evidence without importing backend business logic. |
| `scripts/start-test-backend.py`; `run_auth_tests.py`; `verify-phase3.ps1` | Add | Guarded test API process, separate QA execution and repeatable verification. |

The initial Phase 2 guide remains a historical record of the schema foundation. Current API scope is the [implemented inventory](../api/endpoints.md); schema evolution is in [migration history](../database/migration-history.md). Final evidence, unresolved limits and the next authorized phase must be read from the current verification record and project state.
