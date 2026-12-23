# Database migration history

Updated **16 December 2026, Asia/Calcutta**. Current reviewed head: **0006_policy_publication_keys**. Both development and isolated test have this revision applied; both model drift checks report no new operations.

| Revision | Parent | Implemented change | Verification scope |
| --- | --- | --- | --- |
| `0001_initial_schema` | base | Fourteen initial identity/RBAC/session/applicant/product/draft/financial/history/audit tables; named constraints/indexes; btree_gist period exclusion; published-product protection; scoped runtime grants. | Applied to both databases in Phase 2; isolated base/head rebuild and reseed passed. See [Phase 2 results](../testing/phase-2-verification.md). |
| `0002_authentication` | `0001_initial_schema` | Adds `users.privacy_accepted_at`; account-token `issued_security_version` and `revoked_at` with checks; `auth_rate_limits` and encrypted `notifications` outbox tables/indexes; grants selected runtime roles DML on the two new tables. | Applied to both databases; current revision and model drift checked. Authentication/mail/QA execution outcomes are recorded in [Phase 3 results](../testing/phase-3-verification.md). |
| `0003_loan_management` | `0002_authentication` | Adds applicant revision/check, synthetic loan evidence reference, withdrawal reason, and durable scoped `idempotency_requests` with unique keys, JSON result, original revision/status and resource index. Runtime receives SELECT/INSERT only on the new table. | Applied to both databases with clean drift checks. Behavioral evidence belongs in [Phase 5 results](../testing/phase-5-verification.md); no new downgrade rehearsal. |
| `0004_synthetic_kyc` | `0003_loan_management` | Adds KYC cases, encrypted document versions, durable verification operations, append-only attempts, atomic synthetic identity claims and isolated mock controls. Adds named constraints/indexes, a completed-verification UPDATE guard and scoped runtime grants. | Applied to both databases with clean drift checks. No new downgrade rehearsal; behavior is recorded in [Phase 7 results](../testing/phase-7-verification.md). |
| `0005_decision_engine` | `0004_synthetic_kyc` | Adds immutable policy versions, fenced execution claims, automatic decisions, evaluator assignments and append-only provider attempts; one active execution/automatic outcome, scoped grants and completed-result guards. | Both databases applied with clean drift checks; actual claim/replay/authority/rule behavior in [Phase 8 results](../testing/phase-8-verification.md). No downgrade rehearsal. |
| `0006_policy_publication_keys` | `0005_decision_engine` | Adds author-scoped publication key/uniqueness and key-author consistency to policy rows. Preserves the applied 0005 and the old loan idempotency resource FK. | Both applied with clean drift checks; runtime publication/replay and immutable payload checks passed. No downgrade rehearsal. |

Revision sources: [0001 initial schema](../../backend/migrations/versions/0001_initial_schema_initial_relational_foundation.py), [0002 authentication](../../backend/migrations/versions/0002_authentication_account_security_and_delivery.py), [0003 loan management](../../backend/migrations/versions/0003_loan_management_revisioned_drafts.py), [0004 synthetic KYC](../../backend/migrations/versions/0004_synthetic_kyc.py). There are now **28 application tables** plus Alembic's version table. Phase 8 sources: [0005 decision tables](../../backend/migrations/versions/0005_decision_engine_versioned_policies_and_fenced_decisions.py), [0006 publication keys](../../backend/migrations/versions/0006_policy_publication_keys.py). Accepted revisions are preserved; 0004 creates empty KYC tables without rewriting historical loans/calculations or replay payloads.

Development migration ownership is `loanquality_migrator`, with `loanquality_app` as the runtime role. Test ownership is `loanquality_test`, with `loanquality_test_runtime` as runtime. Local setup reconciles this role configuration and generates missing private authentication keys independently of Alembic. It preserves existing credentials. Seeds create reviewed role/permission/product/policy references and no account or default password.

Phase 6 needs no relational migration. New submissions use the existing JSONB snapshot with schema version 2 and a versioned financial calculation/full bounded schedule; old schema-version-1 snapshots and cached idempotency responses are preserved. Derived ratios/signed aggregates are canonical strings inside this JSON, so they are not truncated into an input-sized NUMERIC column. No new table or accepted migration edit is introduced. See [ADR 0003](../architecture/adr-0003-versioned-financial-calculations.md).

From the project root in PowerShell:

```powershell
& '.\scripts\migrate-database.ps1' -Environment development
& '.\scripts\migrate-database.ps1' -Environment test
& '.\scripts\migrate-database.ps1' -Environment development -Action current
& '.\scripts\migrate-database.ps1' -Environment test -Action current
& '.\scripts\migrate-database.ps1' -Environment development -Action check
& '.\scripts\migrate-database.ps1' -Environment test -Action check
```

The wrapper requires an explicit environment and validates the configured and actual loopback database identity. Accepted revision files are historical snapshots; later changes require new reviewed revisions. A clean metadata comparison does not independently prove every grant, application rule or trigger; the integration suites supply separate behavioral evidence.

Downgrade removes schema/data and is restricted to the isolated test environment with explicit opt-in and a live database guard. The optional [migration-cycle helper](phase-2-database.md#controlled-rollback-rehearsal) now refuses persisted notification/rate-limit rows as well as other non-reference records. `0002` downgrade drops its two tables, checks and added columns before `0001` can remove the initial schema. The helper rebuilds and reseeds the accepted head; `btree_gist` is retained. Ordinary Phase 3 verification performs no destructive migration cycle. Do not run a reset to bypass retained accounts, audit records or test counters.

`0003` downgrade is also restricted to an explicitly opted-in test target. It removes saved replay results and the added metadata, so ordinary verification does not run it. The migration-cycle helper includes idempotency rows in its non-reference-data guard; retained state must not be deleted to bypass it.

See [Phase 2's historical database guide](phase-2-database.md), [the authentication guide](../authentication/phase-3-authentication.md) and [the loan management guide](../loans/phase-5-loan-management.md). No unexecuted rollback/rebuild is claimed as a new Phase 5 result here.

Phase 8 runtime grants retain SELECT/INSERT only on policies, decisions and provider attempts, SELECT only on evaluator assignments, and bounded UPDATE support on executions. Three triggers protect published/completed evidence. The seed policy checksum is checked rather than rewritten; final reference counts are five roles, 25 permissions, five products and one policy. The reset helper refuses execution/decision/assignment rows or non-seed policy versions. Both new downgrade paths require the explicit isolated-test opt-in and live target guard; neither was executed in Phase 8.
