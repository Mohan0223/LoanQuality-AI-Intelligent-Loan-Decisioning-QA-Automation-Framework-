# Phase 6 execution record

Tests executed **5 December 2026, Asia/Calcutta**; handoff/cleanup checked **6 December 2026** on the existing Windows/Python 3.13/PostgreSQL 18/Node 24 environment. The scope is synthetic financial calculations and the prior account/loan regression, without underwriting or real payments.

Final integrated verifier: **scripts/verify-phase6.ps1 completed with exit code 0** after the fixture-scope correction. All four final JUnit suites have zero failures, errors and skips. Recorded suite times are backend 37.813s, SQL 1.237s, HTTP 4.229s and browser 56.853s; these are not performance benchmark results.

## Observed results

| Suite/check | Actual passing scope | Artifacts |
| --- | --- | --- |
| Backend | **229 passed**: prior 150 plus 52 pure financial cases and 27 financial API/compatibility cases. | `backend/reports/phase6-backend.html`, `.xml` |
| Independent PostgreSQL | **26 passed** against guarded real PostgreSQL transactions. | `qa/reports/phase6-database.html`, `.xml` |
| Independent live HTTP | **16 passed**: prior twelve plus four independent financial cases with scenario/boundary matrices. | `qa/reports/phase6-auth-http.html`, `.xml` |
| Independent Edge browser | **26 passed** after the fixture-scope correction: prior 23 plus three financial journeys. | `qa/reports/phase6-browser.html`, `.xml` |
| Frontend | TypeScript/Vite production build passed, 2,362 modules; installed top-level npm dependencies checked. No new package. | Local build/`npm ls --depth=0` results. |
| Python | Backend Ruff lint/format (51 files), strict MyPy (47 source files), scoped independent QA/runner lint/format (15 files), and both pip consistency checks passed. | Local command results. |
| Migration | Both databases remain at **0003_loan_management (head)**; both model drift checks clean. | No new migration, reset or downgrade rehearsal. |

**297 distinct passing cases** across the four suites. Repeated targeted/development runs are excluded. These are generated HTML/JUnit outputs retained locally and ignored by Git; this reviewed summary stays in source. Earlier phase artifacts retain their own names.

## Financial correctness and independent oracles

[The pure engine suite](../../backend/tests/test_finance.py) verifies eight payment scenarios against exact Fraction discounted-cashflow sums, rather than copying the production closed-form annuity expression. Explicit zero/nonzero examples and accounting identities verify each schedule row and total. Cases include:

- Zero rate with both exact and adjusted final installments; minimum/maximum principal; one-month and 360-month calculator tenures; minimum positive rate and the supported maximum rate.
- Separation of theoretical repayment from actual cent-rounded schedule totals. INR 100,000/12%/12 gives EMI 8,884.88, final 8,884.85, theoretical total 106,618.55 and scheduled total 106,618.53.
- The extreme INR 10,000/100%/360 example with final 10,833.33 and a large-final-payment warning. A minimum positive rate can produce zero posted schedule interest under the declared monthly-cent convention; it is not silently substituted with theoretical interest.
- Exact 35%/50% DTI neighbors, including values mathematically above a threshold whose twelve-decimal display rounds back to that threshold. Budget equality and one-paisa failure, zero/missing/tiny income, and large signed aggregates beyond an individual input money column's capacity.
- An independent single-payment effective-cost oracle, fee/no-fee scenarios, unsupported values and strict types/precision, and isolation from a caller's hostile Decimal precision/rounding/traps.

[Independent QA's oracle](../../qa/fixtures/finance_oracle.py) uses exact rational discounted unit cashflows for regular EMI and integer cents/rational interest for full schedule expectations. [Four live HTTP cases](../../qa/tests/auth/test_finance.py) compare six scenarios, gather every page of long schedules, verify remaining principal and reconcile all schedule rows. The disclosed effective rate must reproduce net proceeds through discounted actual cashflows within INR 0.0001; annualization has a separate disclosure-precision tolerance. These tests import no application code.

The HTTP matrices also exercise exact DTI/budget neighbors, displayed-threshold rounding, zero/tiny income, unsafe-request CSRF, invalid numeric types, unsupported fee timing, injected EMI/risk fields, bounded pages/installments, readonly preview behavior and frozen/legacy sources. The calculator creates no application. Owned calculations use the published rate and preserve submission inputs.

## Authority and persistence

[The 27 backend financial API cases](../../backend/tests/test_finance_api.py) verify access for the five product-reading roles to the standalone scenario, authentication/bound CSRF, decimal-string OpenAPI input types, invalid request/result injection, paging and remaining principal, incomplete saved inputs, and ownership/staff denials.

New submission schema version 2 retains the complete engine result, algorithm version and bounded schedule. Tests read the result through a new request, modify the current financial row and retire the product only inside the isolated fixture, and confirm the saved calculation remains unchanged. Withdrawal preserves the original submission replay. A simulated historical schema-version-1 record is recomputed read-only and labeled as such; its snapshot and saved idempotency response remain unchanged. Actor/loan/product locking prevents mixing a loan revision with a concurrent financial save. No committed preview/write stress test beyond the existing create/submit concurrency cases is claimed.

The database head stays at 0003 because the result uses the existing JSONB snapshot. Input money retains NUMERIC(18,2); derived large signed amounts/ratios are canonical strings in the result, without overflow into an input-sized column. No accepted migration was edited and no historical snapshot was backfilled.

## Browser evidence

[Three financial browser cases](../../qa/tests/frontend/test_finance_pages.py) use the real test API and installed Edge:

1. An illustrative zero-rate/35% DTI scenario matches visible API values, remaining principal after six payments is correct, editing clears the old result, and a positive-rate result matches the independent oracle. SQL confirms no loan was created.
2. At 390-pixel width, zero income displays undefined ratios, the supported high-rate/long-tenure scenario displays its large final installment warning, paged installments advance correctly, and remaining principal after the final installment is zero. The page has no document-wide horizontal overflow.
3. An owned saved draft uses its published rate, editing the requested amount clears the previous preview, recalculation reflects the new saved revision, and submission/detail retrieve the frozen stored result.

Existing account, mobile navigation, shared-cookie, outage and identity-race cases run alongside these. The new result panel rejects superseded responses and checks loan ID/revision before display. This does not establish full accessibility conformance, other-browser behavior or visual-regression acceptance.

## Failures and fixes

- The first backend integration run had **53 passed, 1 failed**. Submission returned a calculation in memory, but a query/autoflush persisted the JSON before its nested calculation was added. The fix assembles the complete JSON before assigning it to the model. The corrected focused integration run passed 26; the later OpenAPI contract case brings this area to 27 in the full suite. Failed files remain `backend/reports/phase6-finance-integration-failed-json-autoflush.*`.
- The first integrated browser run had **25 passed, 1 failed**. Its last cross-account fixture login hit the shared loopback attempt limit. Private safe logs showed 23 successful logins, six credential failures and two 429s: one intentional identity-limit response and one unintended cross-test IP-limit response. The failed report remains `qa/reports/phase6-browser-failed-744331fe15a449a79799bc33ee8791c2.*`.
- Browser cleanup now resets only the exact login/IP HMAC bucket belonging to the runner's temporary signing scope, after checking the live test API and database identity. The marker/key is supplied only by the owned runner. It leaves identity counters, production settings and all within-case limits intact. External/persistent signing scopes are not reset. The 26-case browser rerun passed, including the intentional rate-limit guidance and account-switch cases.
- During contract review, generated OpenAPI incorrectly offered JSON numbers for Decimal inputs despite runtime string validation. Explicit schema input types now declare strings; the new API contract case verifies principal, rate and fee types.

These failures are retained as failures, not included as passing development runs. The final passing totals exclude repetitions.

## Isolation, artifacts and remaining limits

Backend rollback fixtures and committed synthetic QA cleanup retain the existing database/owner guards. The HTTP/browser wrappers own ports 8001/5173 and stop only their child processes. They use ephemeral test signing/rate scopes while preserving persistent development/test keys. SQL cleanup is limited to generated fixture accounts and their loan/auth children; unrelated audit/counter state is preserved.

Actual empty-calculator, product and public account/component/mobile screenshots use Phase 6 names. The empty calculator was visually inspected without entered private finance or credentials. A bounded scan of **18 Phase 6 HTML/XML artifacts** found no configured URLs/database passwords/signing/mail keys, known fixture passwords or JWT-shaped strings. It is not a full secret audit. Local ignored email captures deliberately carry synthetic verification/reset tokens.

Final runtime-role checks found zero users, applicants, applications, financial profiles, status history, idempotency records, session families, refresh/account tokens and notifications in both databases. Each retains five roles, 25 permissions and five products. Existing anonymous audit metadata and unrelated HMAC counters remain intentionally. Ports 8001/5173 were free and the project PostgreSQL cluster was stopped with data/keys preserved. One-off handoff SQL reads initially timed out in the default execution context; the same guarded checks completed in the local setup context before shutdown. Those checks are separate from the automated-suite results above.

The [RTM](../rtm/requirements-traceability.csv) now has **84 rows: 40 PARTIAL and 44 PLANNED**. Financial rows FR-FIN-001–004 gain scoped evidence; the calculated application preview and pinned product/calculation evidence are extended. Whole requirement acceptance, verified provider/decision integration and broader project criteria remain pending.

See [ADR 0003](../architecture/adr-0003-versioned-financial-calculations.md) and [the implementation guide](../finance/phase-6-financial-calculations.md) for exact supported arithmetic, fee/timing, source authority and replay contracts. Zero fee on an owned estimate means no fee assumed. An effective-cost estimate is not regulatory APR. A budget indication concerns the regular EMI and does not prove capacity for a larger final installment. No eligibility, offer, decision, KYC verification, payment recording, prepayment, penalty or irregular-date handling is implemented here.

Only installed Edge on Windows was tested. Production security/load, coverage percentages, long-running stress, full accessibility, cross-platform CI and deployment remain unverified. Upload/mock KYC is Phase 7; risk/decision execution is Phase 8. Full product administration, staff assignment/review, summaries/notifications and graph/workflow/ML remain later work.
