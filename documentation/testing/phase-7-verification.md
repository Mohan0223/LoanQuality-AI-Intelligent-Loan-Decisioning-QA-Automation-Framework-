# Phase 7 verification record

Executed and handed off **13 December 2026, Asia/Calcutta**. Phase 7 adds controlled synthetic evidence, mock KYC and typed mock-provider contracts. **scripts/verify-phase7.ps1 completed with exit code 0.** This is scoped educational implementation evidence, not acceptance of the full lending platform.

## Final observed results

| Check | Result | Saved artifacts |
| --- | --- | --- |
| Backend | **388 passed**, zero failures/errors/skips; 74.08 seconds. | `backend/reports/phase7-backend.html`, `.xml` |
| Independent PostgreSQL | **26 passed**, zero failures/errors/skips; 1.43 seconds. | `qa/reports/phase7-database.html`, `.xml` |
| Independent live HTTP | **37 passed**, zero failures/errors/skips; 15.32 seconds. | `qa/reports/phase7-auth-http.html`, `.xml` |
| Independent Edge browser | **30 passed**, zero failures/errors/skips; 68.89 seconds. | `qa/reports/phase7-browser.html`, `.xml` |
| Frontend/static/dependencies | TypeScript/Vite build: 2,364 modules. Backend Ruff lint/format: 65 files; strict MyPy: 60 files. Scoped independent QA/runner Ruff lint/format: 18 files. Both pip checks and installed top-level npm graph passed. | Gate output and pinned lock files. |
| Migrations | Both databases at **0004_synthetic_kyc**, both drift checks clean; **23 application tables** plus Alembic's version table. | Migration wrapper output. |

**481 distinct passing cases**. Repeated focused runs are excluded. Compared with Phase 6's 297, this adds 159 backend cases, 21 independent HTTP cases and four browser journeys. Existing 26 independent SQL cases remain a baseline regression; new KYC grant/encryption assertions run in the live HTTP suite and new retention/concurrency assertions run in backend integration tests. No new migration downgrade/rebuild was executed.

Run from project-root PowerShell with dependencies installed:

```powershell
& './scripts/setup-local.ps1' -PythonExe 'D:/Anaconda/python.exe'
& './scripts/verify-phase7.ps1'
```

Keep ports 8001/5173 free. The verifier owns and stops its API/frontend children. It uses the isolated test database, ephemeral test signing/rate scopes and private local mail capture; persistent development/test keys remain unchanged. Tests use fresh absolute temporary/cache paths under the workspace. PostgreSQL must remain available throughout the gate.

## What the added cases establish

[66 document-I/O cases](../../backend/tests/test_kyc_io.py) test canonical PDF/PNG/JPEG generation and exact validation, synthetic metadata binding, MIME/extension/signature disagreements, malformed/modified content, filenames, traversal/control characters, size bounds and cross-application/key mismatch. The application accepts only unchanged server-generated templates; no arbitrary real file parser or malware-scanning assurance is claimed.

[58 provider cases](../../backend/tests/test_mock_providers.py) exercise strict identity, credit, income, fraud and notification contracts, typed facts, malformed/partial/changed schemas, coded attempts, stable provider idempotency, bounded timeouts and retry classifications. KYC calls **identity only**. The other adapters are tested contracts for future composition; applicant declarations are not relabeled verified financial facts.

[26 KYC domain cases](../../backend/tests/test_kyc_domain.py) exercise HTTP authorization/CSRF/ownership, authentication before body consumption, empty and actual chunked-size limits, three formats, encrypted persistence/private downloads, case/evidence revisions, original upload/check replay, expiration and UTC date boundaries, mismatch/duplicate identities, local missing-evidence review, provider failures and explicit retry, interrupted-claim recovery, and finalization fences after evidence, account or application changes. Loan submission/calculation history stays independent and assessment remains unavailable.

[Two committed concurrency cases](../../backend/tests/test_kyc_concurrency.py) use separate PostgreSQL transactions and controlled thread synchronization. Two owners reach provider completion together for one SYN-ID: one becomes VERIFIED and the other MANUAL_REVIEW, with one persisted identity claim. A second connection withdraws and commits while the first provider is paused; releasing the successful provider then yields a 503 with APPLICATION_WITHDRAWN. This establishes that provider waits hold no actor/loan/case transaction locks and that a late success cannot overwrite withdrawal. It is not a long-running stress test.

[Seven retention cases](../../backend/tests/test_kyc_retention.py) verify dry-run behavior, bounded settings, expired/superseded content purging, protected PENDING references, preserved unexpired VERIFIED references, retained metadata/history and redacted audit events. The helper takes the loan lock and rechecks eligibility before applying. It removes encrypted bytes, not schema or files. Backup/restore timing and operational-scale retention remain unverified.

[21 independent KYC HTTP cases](../../qa/tests/auth/test_kyc.py) import no backend modules. They obtain templates through the API, compare download hashes, inspect encrypted bytes using guarded SQL, reject hostile uploads and applicant-written outcomes, check revisions/replays, exercise provider business and technical outcomes, and verify runtime mutation/control restrictions. Operator scenario injection requires both the exact test database owner identity and the exact generated owner/application.

## Browser evidence

[Four KYC browser journeys](../../qa/tests/frontend/test_kyc_pages.py) use installed Edge and the real API/database:

1. Download and upload PDF/PNG/JPEG evidence, verify it, download identical private identity bytes, navigate within the SPA, withdraw through another request and re-enter the cached KYC route. A fresh read closes upload capabilities.
2. Missing evidence produces MANUAL_REVIEW; a complete expired set produces EXPIRED with downloads disabled.
3. An operator-controlled HTTP 503 produces three recorded attempts and SERVICE_UNAVAILABLE. An explicit new-key retry after provider recovery produces a different verification operation and VERIFIED.
4. Upload succeeds, then the status read fails. The portal shows Refresh required, disables new operations, offers no uncertain-write replay, and reloads the recorded evidence without another upload.

The real empty KYC page was captured in `qa/reports/phase7-kyc-empty.png` and visually inspected. Phase 7 public/account/product/mobile screenshots were also captured without entered credentials. Existing financial and session journeys ran in the same full suite. Full screen-reader/accessibility, visual-regression acceptance and other browsers remain unverified.

## Defects and environmental failures

- Review found that unlocked status reads could combine an old case revision with a newly uploaded document set. Status now takes short actor/loan/case locks. Provider calls still happen after claim commit and lock release.
- Metadata queries previously selected encrypted content for every document. They now explicitly defer the blob with lazy access forbidden; availability uses the database-constrained purge marker. Downloads alone load/decrypt content. Template download names now include a fresh nonce so repeated downloads need no browser-added filename suffix.
- The frontend originally risked adopting cached or historical replay capabilities. Route entry now obtains a fresh initial status, and confirmed writes refresh status separately. A failed follow-up GET requires refresh and does not turn a confirmed upload into an uncertain write. The two relevant browser journeys passed.
- Early retention/focused attempts could not connect to a stopped project cluster. Preserved reports include `phase7-retention-failed-sandbox-connection.*`, `phase7-retention-failed-cluster-stopped.*` and `phase7-kyc-focused-failed-connection.*`. Setup immediately followed by guarded tests resolved connectivity without resetting schema/data.
- Live registration timed out before KYC. A temporary stack diagnostic traced the wait to Python temporary-file creation in the private test-mail directory: its Windows owner-only ACL belonged to the sandbox user and excluded the local runner user. Access was granted to that specific intended local user, without public access. The one-failure report is retained as `qa/reports/phase7-auth-http-failed-integration.*`; interrupted diagnostic runs are not counted as final suites. The corrected HTTP suite and final gate passed.
- Two generated accounts from interrupted registration attempts remained after late commit. Cleanup required their exact fixture name, synthetic email pattern and observed creation timestamps, then deleted only those accounts and dependent token/outbox/audit records. No unrelated data or global counters were reset.

## Final isolation and limits

A bounded scan of **28 Phase 7 HTML/XML artifacts**, including retained failed reports, found no configured URLs/database passwords/signing/mail/document keys, known QA fixture passwords or JWT-shaped strings. It is not a full secret audit; ignored local mail captures deliberately contain synthetic account tokens.

Final guarded reads found **zero** users, applicants, loans, financial profiles, status histories, idempotency rows, session families, refresh/account tokens, notifications and all six KYC/control table rows in both databases. Both preserve five roles, 25 permissions and five products. Runtime document/attempt/claim mutation denials and development/test mock-control visibility were rechecked. Unrelated anonymous audit/HMAC counters remain. Ports 8001/5173 were free; the project PostgreSQL cluster was stopped with catalog, data and keys preserved.

The [RTM](../rtm/requirements-traceability.csv) has **84 rows: 45 PARTIAL and 39 PLANNED**. FR-KYC-001–003 gain scoped synthetic-file/provider evidence; NFR-011 gains request/attempt/audit evidence and NFR-013 gains retention evidence. No whole requirement is accepted. Backup/restore targets, decision-run tracing and broader acceptance remain pending.

See [the implementation guide](../kyc/phase-7-synthetic-kyc.md) and [ADR 0004](../architecture/adr-0004-controlled-synthetic-kyc.md) for exact contracts, limits, maintenance commands and file purposes. No real identity verification, arbitrary uploads, malware assurance, credit/income/fraud assessment composition, assigned staff review, loan decision, payment, circuit breaker, asynchronous callbacks or real provider integration is claimed. Production security/load, coverage percentages, cross-platform CI and deployment remain unverified. **Phase 8 risk/decision rules are next.**
