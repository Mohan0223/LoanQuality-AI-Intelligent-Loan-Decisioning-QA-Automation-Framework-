# Phase 10 verification record

Scope: independent Playwright configuration/page objects, synthetic journey factories, regression extensions, privacy-scoped diagnostics and fail-closed reporting. This is automated execution, not human manual acceptance. The Phase 9 pack retains 104 NOT_RUN human cases. The earlier Phase 8 599-case full-stack baseline remains historical; no backend/API/SQL full gate rerun is implied by this phase.

Implementation and the Edge/Chromium runs were recorded on **16 December 2026**. Interrupted Firefox verification was resumed, Firefox/WebKit completed and final cleanup was verified on **23 December 2026**. Per-action/context timestamps remain in the retained artifacts; earlier evidence was preserved.

[The framework guide](phase-10-playwright.md) documents installation, exact commands, file responsibilities, supported selections, isolation, locator strategy, failure handling and later dependencies. Browser binaries were downloaded using the locked **Playwright1.65.2** QA interpreter into `.local/playwright-browsers`: Chromium1255, Firefox1572 and WebKit2388 plus FFmpeg1013/Winldd1007. Runtime browser versions come from the actual context metadata rather than assumed system versions. No Python/frontend package version changed.

## Test scope and retained failures

The suite expands from 33 to **37 distinct browser cases**: one additional Manual review outcome and three integrity cases for cross-owner draft denial, a fresh unauthenticated context and authenticated submission replay. Replay compares the recorded data/ETag/replay header and checks PostgreSQL has exactly one execution and one outcome. The new routing case does not claim staff resolution. Existing tests remain semantically intact while reusable helpers move out of test files into flows/page objects.

During integration, runner parameter collision caused collection errors before application testing; the selected test-node parameter had been overwritten with the Node executable. The executable now has its own variable, and Pytest explicitly loads its configuration/plugin. The retained zero-case report was not treated as success.

The initial collected run had **33 passed, 4 failed**. Three new assertions incorrectly assumed the KYC-style 404 envelope for a loan resource, a mandatory query string on sign-in redirects, and case-insensitive Playwright header-dict keys. They now assert the documented loan error envelope, accept the supported plain sign-in redirect, and use lower-case response header keys. The fourth failure came from the public diagnostic fixture's mocked session response; it now permits the real unauthenticated read and still blocks auth/mutating operations. No product defect or application source change was claimed for these harness corrections. Unique failed HTML/XML and masked screenshots are retained under `qa/reports/phase10*` and the per-run artifact directory.

The five affected cases subsequently passed (**5 passed, 32 deselected**, 23.04s) before the final full gate. These repeated case executions are excluded from the final distinct-case total. Safe screenshots for the owner-denial and approved replay states were inspected. Business contexts retain no trace/video; restricted public contexts do, only on failure.

## Final execution

| Engine | Observed version | Final scope | Result |
| --- | --- | --- | --- |
| Microsoft Edge | 159.0.4402.55 | Full implemented regression | **37 passed**, zero failures/errors/skips, 162.634s |
| Chromium | 159.0.8154.6 | Two public readiness/recovery checks and authenticated fresh-context isolation | **3 passed**, 34 deselected, zero failures/errors/skips, 9.557s |
| Firefox | 159.0 | Same three-case compatibility sample | **3 passed**, 34 deselected, zero failures/errors/skips, 11.546s |
| WebKit | 27.2 | Same three-case compatibility sample | **3 passed**, 34 deselected, zero failures/errors/skips, 5.548s |

That is **46 passing browser executions covering 37 distinct UI cases**, not 46 unique logical cases or a full four-browser regression. [Machine-readable results](phase-10-results.json) link exact structured executions, browser versions and source fingerprints. HTML/JUnit files remain `qa/reports/phase10-edge-browser.*` and `phase10-{chromium,firefox,webkit}-browser-targeted.*`. The broad source fingerprint includes application/QA/scripts and excludes reports/private virtual environments. The Edge fingerprint differs from the later compatibility fingerprints because the verifier's additional artifact-existence checks were added afterward; application and QA test source did not change between these final runs.

The current regression gate includes frontend TypeScript/Vite, scoped Ruff lint/format, 16 framework/manual-evidence checks, canonical workbook/RTM validation, the selected browser suite and a separately expected diagnostic failure. Seven new report-gate tests reject missing, malformed, empty, skipped, counter-inconsistent or hidden-failure JUnit evidence. Nine earlier manual-evidence tests are rechecks, not newly discovered cases. Required report skips/empty selections remain nonzero.

**16 framework checks passed**, with zero failures/errors/skips; [retained output](../../qa/reports/phase10-framework.txt). Scoped Ruff lint/format passed for 26 files, independent QA `pip check` passed, and TypeScript/Vite built 2,364 modules. Canonical CSV/workbook validation passed and the RTM workbook was refreshed. RTM implementation status is **57 PARTIAL, 27 PLANNED**: independent QA and critical E2E requirements gain partial evidence; manual resolution/parallel/detached-checkout acceptance remain pending. No whole requirement is accepted, and all 104 human cases remain NOT_RUN.

## Diagnostic probe and sensitive evidence

The explicit public probe reached real Connected readiness and then failed with `INTENTIONAL_DIAGNOSTIC_PROBE`: exactly **one expected failure**, zero errors, exit1. It is excluded from passing application counts. The retained PNG is25,587 bytes, WebM97,113 bytes and trace ZIP187,405 bytes. PNG/EBML signatures, nonempty files, ZIP integrity and trace events were verified. The probe screenshot was visually inspected and shows the unauthenticated test environment Connected. Public passing contexts retained no trace/video; business contexts use masked screenshots only. The final structured execution reports preserve setup/call/teardown outcomes.

A bounded scan of **119 artifacts**, including failed HTML/XML, structured context/execution JSON, both retained public trace ZIP contents and the two Phase 10 guides, found no known configured/test credential/key/URL or JWT-shaped matches. Generated password values are redacted by the failure hook; raw authentication traces were never enabled. Private mail was excluded. This is a bounded check rather than a comprehensive secret guarantee. AST inspection of **33 independent QA source files** found no backend/application imports.

## Interruption and final handoff

The December16 Firefox run was interrupted before context/execute completion. Its incomplete run directory was preserved. The resumed Firefox/WebKit runs passed on December23. Initial final-state checks correctly rejected one leftover generated user and its session/token/mail records from the interrupted run. Exact UUID, generated email/name, account creation time17:54:37UTC and matching incomplete context directory creation17:54:35UTC established fixture ownership. Cleanup removed that one account and its dependent records/mail capture only; it did not truncate/reset tables or remove unrelated counters.

The subsequent guarded handoff passed in both databases: zero account/session/loan/finance/KYC/control/decision fixtures; head **0006_policy_publication_keys**; **28 application tables**, five roles,25 permissions,five products and one checksum-checked seed policy;18 runtime privilege assertions and three immutable triggers per database. Owned ports8001/5173 were free. The project PostgreSQL cluster was stopped with catalogs/data/keys preserved. No external service, Git publication or deployment occurred.

## Limits

Only synthetic local services and guarded test data were used. Manual review resolution, staff recovery UI, Allure, pytest-xdist/parallel business workers, CI, full load/security/accessibility/visual testing and complete cross-browser regression remain separate later work. Headed execution is configurable but is not claimed as executed. Human acceptance remains pending. Reports and local mail are not published; a bounded known-secret scan cannot establish a comprehensive secret audit.
