# Phase 2 verification record

Recorded **30 November 2026, Asia/Calcutta**. Scope: initial PostgreSQL persistence and migration safety; application version remains 0.1.0. No registration, login, loan submission endpoint or lending outcome is claimed implemented.

## Final observed checks

| Check | Actual result | Evidence |
| --- | --- | --- |
| Backend | **27 passed**, zero failures/errors/skips in the final run; includes 14 health/config, four bootstrap-safety, eight maintenance-target and one reset opt-in case. | [HTML](../../backend/reports/phase2.html), [JUnit](../../backend/reports/phase2.xml). |
| Independent SQL | **26 passed**, zero failures/errors/skips, on real PostgreSQL after the test rebuild. | [HTML](../../qa/reports/phase2-database.html), [JUnit](../../qa/reports/phase2-database.xml), [cases](../../qa/tests/database/test_schema.py). |
| Live API regression | **Three passed** against the running backend after migrations/runtime ownership changes. | [HTML](../../qa/reports/phase2-http.html), [JUnit](../../qa/reports/phase2-http.xml). |
| Static checks | Ruff lint/format passed for application/tests/migrations; strict MyPy passed 20 app/test source files. | [Phase 2 verifier](../../scripts/verify-phase2.ps1). |
| Migration state | Both databases report **0001_initial_schema (head)**; both model comparisons report no new upgrade operations. | Alembic current/check through explicit target wrappers. |
| Seed replay | **Five roles, 25 permission definitions, five version-1 products**; replay did not duplicate records. | Transactional [seed implementation](../../backend/app/db/seed.py) and observed repeated output. |
| Migration cycle | Test schema reached base, then rebuilt to head and reseeded successfully. | [Opt-in rehearsal](../../scripts/verify-migration-cycle.ps1), [implementation](../../backend/app/db/verify_cycle.py). |
| Negative rollback guard | Development downgrade was refused with the expected guard; development remained at head. | Explicit subprocess check; no development schema drop. |
| SQL roles | Four maintenance/runtime roles passed allowed/cross-database-denied connections. Runtime test role could append/read audit and could not UPDATE/DELETE it or create a public table. | Bootstrap and independent SQL cases. |

The phase executed **56 distinct test cases** across these three suites: 27 backend +26 database +3 HTTP. The existing two frontend browser tests were verified in Phase 1 and were not repeated because frontend behavior did not change. Do not add the previous phase's repeated cases to claim a larger unique total.

SQL assertions cover normalized unique email, foreign keys, decimal persistence, negative/NaN finances, one profile/application, submission prerequisites, token digests/expiry/session references, product bounds, overlapping/adjacent periods, immutable published payload/deletion and runtime audit/DDL permissions. Rollback fixtures create only synthetic disabled accounts/unusable digests, not usable login credentials.

## Earlier errors and remediation

The first backend run had **14 passed /12 fixture errors** because the sandbox could not access a different Windows user's global pytest temporary directory. The first workspace-temp attempt repeated those fixture errors because its parent directory had not been created. These were environment/runner defects, not failed financial behavior. Reports are preserved: [first HTML](../../backend/reports/phase2-initial-environment-error.html), [first JUnit](../../backend/reports/phase2-initial-environment-error.xml), [temp-parent HTML](../../backend/reports/phase2-temp-parent-error.html), [temp-parent JUnit](../../backend/reports/phase2-temp-parent-error.xml).

The initial SQL run passed all 26 cases but had a cache-permission warning: environment USERNAME differed from the actual process identity. Its [HTML](../../qa/reports/phase2-initial-cache-warning.html) and [JUnit](../../qa/reports/phase2-initial-cache-warning.xml) were retained. The runner now uses the actual process identity. Backend wrappers validate workspace-local temporary paths, create parents and assign a fresh run directory. Final runs had no warnings; failures were not hidden behind automatic retries.

During implementation, the live identity guard initially rejected PostgreSQL's inet-to-text address with its `/32` mask. It now compares host(inet_server_addr()). SQLAlchemy 2.1's deprecated Result.tuples() calls were also replaced. These corrections were completed before final migration/SQL verification.

## Evidence boundaries

New partial RTM rows: FR-AUTH-001 (account storage/email uniqueness only), FR-AUTH-004 (session/digest storage only), FR-PROD-001 (catalog schema/seeds), FR-PROD-002 (version/period/immutable-payload constraints), FR-AUD-001 (audit storage/runtime privileges only), NFR-001 (decimal storage/integrity constraints only). None is accepted in full. Existing FR-QA-004, FR-OPS-003 and NFR-012 partial evidence now includes migrations/SQL/replay documentation from this phase.

These results support partial persistence evidence for authentication, RBAC, versioned products, drafts, financial storage and audit requirements. They do not establish API authentication/authorization, loan state-machine correctness, financial calculations, decision policies, KYC/fraud, workflow or ML functionality.

Audit append-only protection applies to ordinary runtime SQL roles; database owners/administrators can alter records/controls. Model-drift checks complement actual SQL tests; they do not prove every trigger/grant alone. Database tests use isolated PostgreSQL and never substitute SQLite results.

Raw generated reports remain local/ignored; this committed summary records observed results. Reproduction commands, rollback warning, sample data and phase acceptance are in [the Phase 2 guide](../database/phase-2-database.md).
