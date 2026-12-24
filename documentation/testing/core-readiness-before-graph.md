# Core readiness before graph infrastructure

Status: **HOSTED CI VERIFIED; REMAINING CORE ACCEPTANCE OPEN / PHASE12 IMPLEMENTATION DEFERRED**,24 December2026.

The master prompt's Section6 requires Levels1–2 completion before substantial optional infrastructure. Level2 includes GitHub Actions. The [delivery plan](../planning/04-delivery-plan.md) places graph work after the core gate and specifies explicit documented exceptions. Phase11 completion did not accept the whole platform or override that dependency.

| Gate | Evidence / current limit | Next concrete action |
| --- | --- | --- |
| Core applicant, arithmetic, policy and auth behavior | Scoped local evidence through Phases1–11; current local schemas at0009. | Preserve regression and exact policy/source snapshots. |
| Independent API/UI/SQL/reporting | Phase10/11 actual results, separate QA interpreter and negative report gates. | Reuse the existing verifiers in CI; do not treat manual cases as automated passes. |
| GitHub Actions | Hosted run51285631480 passed at fdd7c67; verified aggregate artifact downloaded. | Preserve the actual URL/SHA/artifact and maintain the working core gates; no further publication approval is pending for these completed CI repairs. |
| Hosted compatibility | Local Windows/PostgreSQL18 verified. The current hosted Windows2025 image advertises PostgreSQL17. | Hosted PostgreSQL17.12 passed the required tests and drift checks; local PostgreSQL18 remains separately verified. |
| Human QA/core acceptance | Planned manual cases and actual agent observations are separate; human results remain NOT_RUN. | Execute the agreed critical manual cases and record reviewer acceptance. |
| Core assigned review/audit/notifications | Local resolution/events and14 review/request routes include explicit request publication/cancellation, owner reads and encrypted local delivery. [Delivery verification](core-evidence-delivery-verification.md) passed772 backend/63 HTTP/32 SQL cases; prior reviewer/applicant/admin UI remains separately verified. Request upload/fresh-verification/UI and broader visibility/notifications remain pending. | Implement controlled fulfillment while preserving original assessment/KYC approval guards; complete the minimal core subset before substantial graph work. |
| Release/recovery/security acceptance | Deployment/restore timing, broad CI/release acceptance and legacy Newman findings remain open. | Retain the explicit risk register and implement the agreed core release checks; do not mark production-ready. |

The next fulfillment domain step is [verified separately](core-fulfillment-domain-verification.md):183 new upload/acceptance cases plus144 existing request/resolution cases passed. [ADR0007](../architecture/adr-0007-supplemental-review-evidence.md) preserves original KYC evidence and requires exact, fresh, completed verification before accepting a supplement. This has no runtime upload/provider adapter yet and does not close the core gate.

Migration0010 now provides the planned persistence resources with six migration/setup safety checks passing. Runtime upload/provider/acceptance routes and their independent authorization/race evidence remain pending.

## Prepared core CI candidate

[The workflow](../../.github/workflows/core-qa.yml) uses a fresh hosted Windows2025 job, exact Python3.13.12/Node24.17.0, full-SHA-pinned official actions and contents-read permission. Checkout does not persist credentials. Setup creates project-private generated database keys and a new isolated cluster; it does not use the runner's system database/password. Existing scripts apply migrations/seed reference catalogs, run the backend and independent QA gates, exercise deliberate diagnostics, check current schemas, and stop only the workspace-owned cluster.

The [hosted image manifest](https://raw.githubusercontent.com/actions/runner-images/main/images/windows/Windows2025-Readme.md) was checked on24 December2026: its PostgreSQL binaries are17, not the locally verified18. The workflow explicitly treats that as pending compatibility. Image contents can change, so the preflight refuses missing binaries. It does not install Neo4j, Docker or external services. Exact action SHAs were read from the official `actions/*` v6 tag references. See [GitHub's secure-use guidance](https://docs.github.com/en/actions/reference/security/secure-use) for least privilege and immutable action pinning.

Generated local keys are registered with GitHub log masking before test execution; two checks cover silent local behavior and workflow-command escaping. Only `ci-results/summary.json` is eligible for upload. [The exporter](../../scripts/export_ci_summary.py) writes aggregate counts, validity/pass flags, source-report hashes, supplied job status and optional commit SHA. It excludes case names, failure text, request/response bodies, headers, cookies, raw HTML/XML, `.env`, mail, traces and videos. A failed/cancelled job cannot become green from previously green reports; missing/empty/skipped/inconsistent report evidence fails closed. Artifact retention is seven days. The subsequent hosted run and downloaded count/hash artifact are recorded in the hosted verification record.

[The backend verifier](../../scripts/verify-core-backend.ps1) creates fresh absolute temporary paths, preserves existing data and uses `core-backend` report names. The local exporter can read current metadata with:

```powershell
& './scripts/verify-core-backend.ps1'
& 'backend/.venv/Scripts/python.exe' scripts/export_ci_summary.py --job-status local
& 'backend/.venv/Scripts/python.exe' -m unittest discover -s scripts/tests -v
```

The local summary combines the backend rerun with retained Phase10/11 reports and therefore does **not** mean all suites were rerun together or that live CI/core acceptance passed. Hosted jobs start from a clean checkout and must generate every required report in that job.

Publication and necessary CI repairs were explicitly approved. The source was pushed and the workflow completed successfully at fdd7c67; the aggregate-only artifact was downloaded and verified. Earlier automatic-review blocks are historical and resolved. The owner selected https://github.com/Mohan0223/LoanQuality-AI-Intelligent-Loan-Decisioning-QA-Automation-Framework-. The approved publication and hosted verification are complete; selecting or publishing a repository alone does not satisfy the remaining human/core acceptance gates. Core authorization and actual evidence, not another “next” or an elapsed date, determine when the graph gate can close. An owner-approved exception must name the deferred requirements and limited graph scope explicitly; no such exception is assumed here.

Hosted outcome: [run51285631480](https://github.com/Mohan0223/LoanQuality-AI-Intelligent-Loan-Decisioning-QA-Automation-Framework-/actions/runs/51285631480) succeeded; see [full evidence](core-ci-verification.md). Historical candidate/preflight statements above are superseded by that observed hosted outcome.
