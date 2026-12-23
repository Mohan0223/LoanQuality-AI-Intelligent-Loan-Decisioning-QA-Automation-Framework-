# Phase 11 verification record

Date: **23 December 2026**. Scope: independent API/database regression, collection/Newman execution, safe reporting and current-schema checks. No application routes, schema migrations or Python pins changed. The Phase 8 full-stack baseline and Phase 10 browser results remain historical; this phase does not add their counts to its runs or execute human cases.

The current logical suite consists of **59 Python HTTP cases** (previous50 plus nine contracts), **30 SQL cases** (previous26 plus four transaction/schema checks) and **27 chained Newman requests**. The positive collection performs150 assertions; those assertions are not150 independent journeys. Seven Node reporter tests and16 existing framework/manual-evidence checks are separate harness checks. [The guide](phase-11-api-database.md) gives exact commands and file purposes.

Initial live HTTP execution passed59 cases. The first SQL execution passed29 and failed one cleanup clause: a literal percent wildcard was interpreted as a Psycopg placeholder. The actual committed/revision assertions had passed. Cleanup now binds the exact generated email instead; one proven disabled fixture from that retained failure was removed by exact UUID/email/name after confirming it had no loans. The corrected SQL run passed30. Failed HTML/XML are retained; no product bug or data-reset action is claimed.

Initial Newman integration exposed a runner diagnostic-flag/socket variable collision, an incorrect KYC status URL, replay assertions sensitive to JSON property order and a sandbox `data` variable collision preventing draft ID chaining. The corrected collection uses the documented `/status`, deep payload equality and a distinct setup variable; the port probe no longer overwrites the diagnostic flag. The first retained run had27 requests/149 assertions/five failing request cases; the next had27/148/two failing cases. These failed runs are not passing coverage. The corrected positive journey passed **27 requests/150 assertions**, zero failures. A separate deliberate probe ran27 requests/151 assertions with **one expected failure** and nonzero exit, excluded from application pass counts.

The patched Newman6.2.3 toolchain has **zero critical, five high and five moderate npm advisory entries**. Exact overrides and the lockfile are preserved. Remaining legacy development-tool advisories are unresolved and restrict this result's acceptance; no security-clean or production-readiness claim is made. The collection is trusted/local only, raw credential-bearing Newman reporters are disabled, and the existing Postman CLI is not represented as a Newman substitute. See the guide's dependency limitation and cited primary documentation.

## Final gate and artifacts

| Layer | Observed result | Evidence |
| --- | --- | --- |
| Live Python HTTP | **59 passed**, zero failures/errors/skips;39.836s | `qa/reports/phase11-auth-http.{html,xml}` |
| Real PostgreSQL | **30 passed**, zero failures/errors/skips;2.466s | `qa/reports/phase11-database.{html,xml}` |
| Newman positive journey | **27 requests,150 assertions**, zero failed request cases | `qa/reports/phase11-newman.{json,html,xml}` |
| Newman negative probe |27 requests,151 assertions, **one specifically expected failure**, exit1 | Separate `phase11-newman-probe.*`; not an application pass |
| Node safe reporter | **7 passed** | `qa/reports/phase11-reporter.txt` |
| Existing framework/evidence checks | **16 passed** | `qa/reports/phase11-framework.txt`; rechecks, not new business cases |
| Static/dependencies | Ruff lint/format16 files; QA pip check; critical-level npm audit passed | Critical0; unresolved high5/moderate5 remain visible |
| Schemas | Both at **0006_policy_publication_keys**, no new upgrade operations/drift | Existing development/test schemas; no reset or blank-database recovery claim |
| Teaching SQL | **9 result sets**, zero writes, final transaction state IDLE | Read-only `qa/sql/phase11-exploration.sql` executed successfully |

[Machine-readable results](phase-11-results.json) preserve exact report counts, scoped source fingerprint, advisory totals, read-only result and guarded final counts. The summed HTTP/SQL/Newman count is not a claim of unique business scenarios or whole-operation coverage. Browser tests and the full backend gate were not rerun for these QA-only changes.

A bounded scan of **31 artifacts**, including retained failed Python/Newman reports, positive/probe output, unit logs, collection/template/coverage JSON and Phase 11 guides, found no known configured/test credential/key/URL or JWT-shaped matches. The environment template's private values were verified blank. Raw Newman summaries/cookies/payloads were not exported. This is not a comprehensive secret audit; private mail is intentionally excluded.

## Final state and limits

Both databases have zero account, applicant, loan, financial, session/token/outbox, KYC/control, decision/execution/provider-attempt and assignment fixtures. Each preserves **28 application tables**, five roles,25 permissions,five products and one checksum-checked seed policy. Eighteen runtime privileges and three immutable triggers were checked per database. Anonymous audit/HMAC rate counters remain; no table truncate/reset occurred. Owned ports8001/5173 were free and the project PostgreSQL cluster was stopped with catalog/data/keys preserved.

RTM remains **57 PARTIAL,27 PLANNED**, with expanded scoped API/database/Newman and transaction evidence. All104 human cases remain NOT_RUN with blank actual/date/evidence fields. No whole requirement is accepted. Remaining limits include legacy high/moderate development-tool advisories, full OpenAPI response-schema validation, live CI, Postman GUI use, operational backup/restore/index benchmarking, external providers and full manual-review resolution.
