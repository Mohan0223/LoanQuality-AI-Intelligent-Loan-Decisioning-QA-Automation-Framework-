# Supplemental evidence fulfillment domain verification

Date: 24 December 2026. Status: **LOCAL DOMAIN STEP VERIFIED; RUNTIME FULFILLMENT NOT ENABLED**.

Implemented [pure upload/acceptance preflight](../../backend/app/services/review_fulfillment_domain.py) and [183 focused cases](../../backend/tests/test_review_fulfillment_domain.py), following [ADR0007](../architecture/adr-0007-supplemental-review-evidence.md). Migration0010 now installs separate submission, verification and acceptance persistence with restricted runtime grants; it has been applied to both local databases. No upload/provider/acceptance API operation or UI is enabled, and existing KYC/resolution code is unchanged.

An upload plan requires a live verified owner with Applicant role/read/KYC capabilities, a current unresolved manual review, an OPEN request bound to the original decision/policy, matching subject/category and unexpired validated document metadata. It enforces one immutable submission per request, remaining application-wide slots and the server-configured size cap. Original decision/policy/assessed-KYC references are retained with one proposed revision increment. The eventual adapter must validate the actual bounded bytes with the existing exact synthetic-template validator; a client descriptor/hash is never sufficient.

Acceptance requires current eligible assigned staff with read/comment capabilities, no self-acceptance, fresh revision, retained content and no previous acceptance. The proof must describe the latest completed verification claim for the exact request/submission/original assessment/category/subject/hash. Only VERIFIED, unexpired results are usable. Completion must precede a bounded lease; verified validity is at most24 hours and bounded by request/document expiry. UTC normalization prevents repeated local hours from extending elapsed-time bounds. The plan stores a private reason and original/proof references, advances one revision and records no business outcome or KYC update.

Final observed checks:

| Check | Result |
| --- | --- |
| New fulfillment domain | **183 passed**, including15 category/format template-validation bridge cases and four foreign/modified-template rejection cases. |
| Adjacent existing guards | **95 request-domain and49 resolution-domain cases passed** in the same run. |
| Combined scoped suite | **327 passed in0.67s**, zero failures/errors/skips; warnings treated as errors. The183/95/49 are subsets of327. |
| Backend static checks | Ruff lint and formatting passed all99 files; strict MyPy passed89 source files. |
| Migration/setup safety | **6 passed in0.81s**; both migration drift checks report no new operations after0010. |
| Manual evidence regression | Nine workbook checks passed in0.59s after the RTM update; canonical CSV and workbook ZIP/XML validation passed. |

From `backend` in PowerShell:

```powershell
& '.venv/Scripts/python.exe' -m ruff check app tests migrations
& '.venv/Scripts/python.exe' -m ruff format --check app tests migrations
& '.venv/Scripts/python.exe' -m mypy app tests
& '.venv/Scripts/python.exe' -m pytest tests/test_review_fulfillment_domain.py tests/test_review_evidence_domain.py tests/test_manual_review.py -q --tb=short -W error -o 'cache_dir=D:/Automated Loan Decisioning QA Framework/.local/fulfillment-domain-cache' --basetemp='D:/Automated Loan Decisioning QA Framework/.local/fulfillment-domain-temp-final' --junitxml=reports/core-fulfillment-domain.xml --html=reports/core-fulfillment-domain.html --self-contained-html
```

Coverage includes owner/role/capability/assignment denial; self-review; scope and original-reference binding; stale/closed/cancelled/expired requests; content retention; one-submission and size/quota limits; descriptor/proof/body strictness; private errors; latest claim, revision, lease and freshness bounds; failed/technical/missing/foreign verification; immutable inputs; offset and repeated-hour timing. Three cases first produce an acceptance plan and then verify that original pending/changed/expired KYC still blocks loan approval. Fifteen cases use the existing template generator/validator across five categories and PDF/PNG/JPEG. No new cryptographic algorithm is introduced; these are functional template-validation checks. This does not establish a live provider operation or transactional storage.

Initial checks exposed formatting/test typing issues and a test filename that lacked the required SYN prefix. After adding lease checks, one future-result test needed a corresponding valid lease to reach its intended acceptance guard. These test setup issues were corrected before the final clean run. No product guard was weakened to make a test pass.

[Aggregate metadata](core-fulfillment-domain-results.json) records domain counts and hashes; it predates migration0010 and remains explicitly scoped to the pure domain suite. Reports stay ignored locally and are not uploaded. A bounded scan of the two domain HTML/XML reports found zero JWT-shaped strings; this is not a comprehensive secret audit. Ports8001/5173/55432 were observed closed after the migration checks. Canonical manual/RTM validation retains130 NOT_RUN human cases and84 requirements (59 PARTIAL/25 PLANNED). Only the derived RTM workbook receives the new domain-evidence link. No new full backend/HTTP/SQL/browser/build/hosted result is claimed. Migration/setup safety passed six cases; no fixture rows were introduced. Provider operations, HTTP ownership/rollback/races/retention and request UI remain pending. Neo4j remains deferred.
