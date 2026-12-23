# Phase 12 preflight and core CI preparation

Date: **23 December2026**. Status: **DESIGN_ONLY; graph implementation NOT_STARTED**. This record is not Neo4j testing or core acceptance.

The original master prompt's Section6 requires Levels1–2 before substantial optional infrastructure; Level2 includes GitHub Actions. The [delivery plan](../planning/04-delivery-plan.md) also gates graph work on core readiness. [Current entry gaps](core-readiness-before-graph.md) were reviewed. No explicit scope exception is recorded. No Neo4j server/driver was installed, graph table migrated, projection delivered, graph query executed or new graph fraud signal enabled.

## Concrete work prepared

- [Graph design](../graph/phase-12-design.md): seven node kinds, canonical relational identity/namespace, constraint/parameterization plan, ownership, bounded queries, projection freshness, immutable decision evidence and transactional outbox/claim/version/recovery contracts. These are proposed requirements, not implemented guarantees.
- [26 planned graph cases](manual/phase-12-graph-planned.csv): constraints, duplicates, sharing/frequency, rollback/outage/retry/restart, stale/out-of-order/late delivery, replacements/tombstones, assignment isolation, parameter safety and reconciliation. Every graph case remains NOT_RUN.
- Current [manual workbook](manual/manual-test-cases.xlsx) now has **130 NOT_RUN cases**:104 prior cases plus26 graph designs. The earlier104-case [CSV baseline](manual/phase-11-baseline-test-cases.csv) is preserved. Human actual/date/evidence fields and execution log remain empty. One existing agent-verified defect remains in the register; no future graph feature was mislabeled as a bug.
- [Core CI workflow](../../.github/workflows/core-qa.yml), [backend verifier](../../scripts/verify-core-backend.ps1), [metadata exporter](../../scripts/export_ci_summary.py) and seven exporter tests. Workflow actions use full commit SHAs resolved from official v6 references; no remote workflow was triggered.

## Actual local checks

| Check | Observed result |
| --- | --- |
| Backend regression | **490 passed**, zero failures/errors/skips;73.92s; `backend/reports/core-backend.{html,xml}`. |
| Backend static/types/dependencies | Ruff75 files, strict MyPy68 source files, backend pip check passed. |
| Framework/evidence checks | **25 passed**: seven CI-export checks, two masking checks and16 existing checks. Includes hidden/orphan failure, required skip, empty/missing report, failed job and private-text omission. |
| Exporter static checks | Ruff lint/format passed for the two new Python files. |
| Workflow static check | **actionlint v1.7.12 passed**; official release archive SHA256 `6e7241b51e6817ea6a047693d8e6fed13b31819c9a0dd6c5a726e1592d22f6e9` verified before execution. This is static validation, not GitHub execution. |
| PowerShell parsing | Seven workflow run blocks and the backend verifier parsed without errors. |
| Verifier exit propagation | The Phase10 verifier now clears the expected probe's native exit1 only after its exact assertion/artifacts validate. Its updated validation tail passed against the retained probe with an initial exit1; no browser rerun is implied. Other failures still throw. |
| CSV/Excel/RTM |130 unique cases and84 requirement mappings validated; graph implementation/execution status remains PLANNED/NOT_RUN. |
| Local CI metadata | Count/hash-only export passed using the fresh backend report plus retained Phase10/11 positive reports. It does not claim a single fresh all-suite run. |

No frontend/API/SQL/full-browser regression rerun was needed for this workflow/design/exporter work; their retained reports are labeled as prior evidence. All current hosted job behavior remains unverified. The hosted Windows2025 candidate selects PostgreSQL17 from the published image manifest; local execution used PostgreSQL18. Pinning actions and passing actionlint do not establish hosted compatibility.

RTM implementation totals remain **57 PARTIAL,27 PLANNED**, with no whole acceptance. FR-ADV-001 gains planned design links only; FR-QA-007 gains workflow/exporter source evidence without a hosted execution claim. Existing legacy Newman high/moderate advisories, human/core acceptance, minimal core review/release dependencies and graph integration remain open.

Final guarded database/catalog state and the bounded artifact scan are recorded after handoff. No repository, remote, commit, push, workflow dispatch or external artifact upload occurred. The repository destination is now confirmed by the owner: https://github.com/Mohan0223/LoanQuality-AI-Intelligent-Loan-Decisioning-QA-Automation-Framework-. Hosted execution is still pending at this preflight record.
