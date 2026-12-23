# Phase 6: Decimal financial calculations

Updated **6 December 2026, Asia/Calcutta**. This guide describes the implemented calculation contract and how to use it. Actual execution outcomes belong in [the Phase 6 verification record](../testing/phase-6-verification.md); commands and test files are not evidence that a run passed.

Phase 6 adds a reusable Decimal engine, an educational EMI calculator, calculations from saved owned applications, amortization/remaining-principal views, declared-budget comparisons and a saved calculation snapshot for new submissions. These calculations do not create an eligibility decision, review task, credit offer or real repayment transaction. Submission still records SUBMITTED with `assessment_available=false`. [ADR 0003](../architecture/adr-0003-versioned-financial-calculations.md) defines the arithmetic and compatibility choices.

## Start and verify on Windows

Run PowerShell from the project root. The existing locked backend, QA and frontend environments are reused; Phase 6 requires no new dependency or relational migration.

```powershell
Set-Location -LiteralPath 'D:/Automated Loan Decisioning QA Framework'
& './scripts/setup-local.ps1' -PythonExe 'D:/Anaconda/python.exe'
& './scripts/migrate-database.ps1' -Environment development
& './scripts/migrate-database.ps1' -Environment test
& './scripts/seed-data.ps1' -Environment development
& './scripts/seed-data.ps1' -Environment test
```

For a first installation, add `-InstallDependencies` to setup and follow [the environment guide](../environment/phase-1-setup.md). Ordinary setup preserves private credentials, signing keys, the existing project cluster and saved records. The database head remains `0003_loan_management`; the new saved calculation fits inside the existing JSON submission snapshot.

Start these in separate project-root terminals:

```powershell
& './scripts/start-backend.ps1'
```

```powershell
& './scripts/start-frontend.ps1'
```

Open http://127.0.0.1:5173. Register and verify a synthetic account through the private local mail capture, then sign in. [The authentication guide](../authentication/phase-3-authentication.md) explains that flow. No default account or password is supplied. API documentation is at http://127.0.0.1:8000/api/v1/docs.

For the current gate, keep PostgreSQL running, free ports 5173/8001, and run:

```powershell
& './scripts/verify-phase6.ps1'
```

The verifier builds the frontend, checks Python dependencies/lint/format/types, runs backend tests, checks both database revisions/drift, and runs independent SQL, live HTTP and Edge browser suites. The HTTP/browser wrappers own their test API on 8001; the browser wrapper owns Vite on 5173. They stop those child processes afterward. Phase 6 reports use separate `phase6-*` labels and preserve earlier phase evidence. No schema reset is part of ordinary verification.

For a focused browser investigation:

```powershell
& './backend/.venv/Scripts/python.exe' './scripts/run_frontend_tests.py' --phase phase6 --match finance
```

Focused browser runs write targeted reports rather than replacing the full gate. Stop foreground development apps with Ctrl+C. `scripts/stop-local-database.ps1` stops only the project cluster while preserving its data.

## Use the portal

The protected **EMI calculator** route is `/emi-calculator`. It requires `product:read`, which the five seeded roles currently possess. It is a standalone illustrative scenario: an entered interest rate does not change a product or an application's authoritative rate.

Enter principal, annual interest percentage and tenure. An optional processing-fee percentage defaults to zero. To obtain the declared-budget/DTI comparison, enter monthly income, existing debt and expenses together, or leave all three blank. **Calculate scenario** sends the inputs to the server. The browser formats returned decimal strings rather than calculating monetary results itself.

The result shows regular EMI, final installment, scheduled repayment, interest, fee, net disbursement, educational effective cost, DTI/budget information and the monthly schedule. **Payments made** asks for remaining principal after the specified number of scheduled installments. It does not record a payment or simulate a prepayment. **Previous installments** and **Next installments** page the schedule.

Editing a scenario clears the old result. For an owned application, use **Calculate saved application** in its calculation panel. This reads the saved amount, tenure, declared finances and server-selected product rate. It never silently saves an edit. Save changed draft inputs first; a dirty or changed revision clears earlier estimates. If a concurrent save produces a different loan revision, reload and review the saved application before calculating again.

New submissions retain their full calculation with the frozen inputs. The detail panel identifies a result saved at submission. An older submission without that result is labeled as a new calculation from its original recorded inputs. The old submission/replay remains unchanged. [The Phase 5 guide](../loans/phase-5-loan-management.md) explains draft editing, revisions, submission and withdrawal.

## Input contract

All monetary/rate values in HTTP JSON are strings. A bare JSON number such as `120000.25` is rejected for a monetary field; use `"120000.25"`. Boolean tenures, negative values, exponent notation, non-finite values, excess decimal precision and unknown result/fee-timing fields are rejected. API errors do not echo the private submitted body.

| Input | Supported rule |
| --- | --- |
| `principal` | INR 10,000–5,000,000 inclusive; at most two decimal places. |
| `annual_interest_rate` | Nominal annual percentage 0–100 inclusive; at most four decimal places. |
| `tenure_months` | Strict integer 1–360 for scenarios. Owned loans retain their 6–360 and narrower product limits. |
| `monthly_income`, `existing_monthly_debt`, `monthly_expenses` | Nonnegative decimal strings with at most sixteen integer and two fractional digits; provide all three or omit/null all three. |
| `processing_fee_percent` | Scenario-only synthetic upfront percentage 0–5 inclusive, up to four decimal places; default `"0.0000"`. |

Owned calculation requests accept no body override for principal, rate, EMI, budget or risk. The product's published rate is authoritative for saved drafts; submitted reads use the saved result or frozen product inputs. The present catalog defines no processing fee, so owned calculations use zero, explicitly meaning **no fee assumed**. This is an estimate convention, not a promise about commercial fees.

## Arithmetic and rounding

The pure engine is version **`DEMO-FIN-1`**, with rounding policy **`DECIMAL34_HALF_UP_MONTHLY_CENTS`**. Each call creates a fresh Decimal context with 34 significant digits and `ROUND_HALF_UP`, so unrelated caller precision/rounding settings do not change its result. Money is displayed as fixed two-place strings, input rates as four-place strings, and reported ratios/percentages as twelve-place strings.

Let `P` be principal, `a` nominal annual percentage interest, `r = a / 1200`, and `n` tenure in months:

```text
For r > 0:
  raw_EMI = P * r * (1 + r)^n / ((1 + r)^n - 1)
For r = 0:
  raw_EMI = P / n
regular_EMI = HALF_UP(raw_EMI, 0.01)
```

The regular EMI is the rounded proposed monthly obligation used in the DTI/budget comparison. The model posts interest monthly on opening principal, rounds that interest to cents, and applies payment first to interest and then principal. Before the final month, payment is capped at the amount still due; the final payment clears the remaining principal and that month's posted interest. A schedule remains bounded by tenure, at most 360 rows.

Each row provides installment number, opening principal, payment, interest, principal paid and closing principal. The accounting identities are:

```text
payment = interest + principal_paid
closing_principal = opening_principal - principal_paid
sum(principal_paid) = original_principal
scheduled_total_repayment = sum(payment)
scheduled_total_interest = scheduled_total_repayment - original_principal
final_closing_principal = 0.00
```

Theoretical repayment is a separate estimate: `HALF_UP(n * raw_EMI, 0.01)`, with theoretical interest equal to that amount minus principal. It need not equal the sum of cent-rounded schedule payments. At zero interest, theoretical and scheduled repayment equal principal exactly; any rounding residue adjusts principal, never interest.

| Illustrative inputs | Regular EMI | Final installment | Theoretical repayment | Scheduled repayment |
| --- | --- | --- | --- | --- |
| INR 120,000, 0%, 12 months | 10,000.00 | 10,000.00 | 120,000.00 | 120,000.00 |
| INR 100,000, 12%, 12 months | 8,884.88 | 8,884.85 | 106,618.55 | 106,618.53 |
| INR 10,000, 100%, 360 months | 833.33 | 10,833.33 | 300,000.00 | 309,998.80 |

These are explainable arithmetic examples under the documented model, not loan offers or test-run claims. The last example deliberately exercises an extreme supported boundary: rounded regular payments do not reduce principal, so the final payment is materially larger. The interface displays the final amount and warning. Never assume final adjustment means only a few paise, and do not use a positive regular-payment budget indication as evidence of capacity for a larger final installment.

## DTI, budget and zero income

For positive income:

```text
existing_DTI_percent = 100 * existing_monthly_debt / monthly_income
projected_DTI_percent = 100 * (existing_monthly_debt + regular_EMI) / monthly_income
disposable_monthly_income = income - debt - expenses - regular_EMI
annual_loan_to_income_ratio = principal / (12 * monthly_income)
```

Loan-to-income is a ratio, not a percentage. DTI bands are LOW up to 35%, MEDIUM above 35% through 50%, and HIGH above 50%. The engine compares exact Decimal cross-products such as `100*(debt+EMI) <= 35*income`; it does not compare a rounded displayed DTI. Consequently, a displayed value of `35.000000000000` may still fall immediately above 35% and be MEDIUM. These bands describe the declared mathematical ratio and produce no risk or underwriting decision.

`WITHIN_DEMO_LIMITS` means projected DTI is at most 50% and disposable income is nonnegative. Equality is included. Otherwise the result is `OUTSIDE_DEMO_LIMITS`, with reason codes for excess projected DTI and/or insufficient monthly surplus. Maximum regular payment within these limits is:

```text
max(0, min(0.5 * income - debt, income - debt - expenses))
```

That capacity is rounded **down** to cents so a rounded-up figure cannot exceed the exact limit. For example, an exact capacity of 10,000.005 is reported as 10,000.00.

With zero income, the engine performs no DTI/loan-to-income division. Ratios and band are null and the indication is `ZERO_INCOME_REVIEW` with the matching reason. This does not change the application's status or create a review task. Missing all three budget inputs produces `NOT_PROVIDED` and null budget/ratio values. Zero income is accepted declared data; it cannot be turned into an approval by this calculation. Derived signed values such as disposable income remain decimal strings in the JSON result rather than being forced into a narrower monetary column.

## Fee and effective borrowing-cost convention

The optional scenario processing fee is `HALF_UP(principal * fee_percent / 100, 0.01)`, deducted once from proceeds at time zero. Net disbursement is principal minus that fee. Scheduled total cost is scheduled interest plus the fee. A zero percentage means no fee is assumed.

The effective-cost estimate solves for the monthly discount rate at which the present value of the actual cent-rounded, end-of-month payments equals initial net proceeds. The engine uses a finite 128-step bisection and annualizes by `((1 + monthly_rate)^12 - 1) * 100`. With zero interest and no fee, the effective cost is exactly zero. A positive fee can create a positive effective cost even when interest is zero.

The convention is `UPFRONT_DEDUCTED_MONTH_END_PAYMENTS`. It assumes equally spaced months and no dates, taxes, irregular periods, capitalized fees, prepayment or penalties. Unsupported fee/timing fields fail validation. The response explicitly includes `is_regulatory_apr=false`; do not present this educational cashflow estimate as a regulatory APR.

## API operations and response

Both operations start with `/api/v1`. Responses use the existing `{data, request_id}` envelope and `no-store` behavior. Authentication, current permission and resource scope remain authoritative.

| Method and route | Authorization and purpose |
| --- | --- |
| POST `/loans/calculate-emi` | `product:read`, trusted Origin, signed bound CSRF cookie/header. Calculate an illustrative scenario without persisting a loan or calculation record. |
| GET `/loans/{loan_id}/calculation` | Current Applicant plus `loan:read_own`; another owner's UUID follows the existing non-disclosing 404 path. Calculate saved inputs or read the retained submitted result. |

Registering the literal calculator route before overlapping loan routes prevents `calculate-emi` from being interpreted as an application UUID. Swagger does not bypass cookie/header checks.

Example scenario body:

```json
{
  "principal": "120000.00",
  "annual_interest_rate": "0.0000",
  "tenure_months": 12,
  "monthly_income": "100000.00",
  "existing_monthly_debt": "25000.00",
  "monthly_expenses": "1000.00",
  "processing_fee_percent": "0.0000"
}
```

Both routes accept `page` (default 1, 1–1,000,000), `page_size` (default 20, maximum 100) and `paid_installments` (default 0, up to this calculation's tenure). A page beyond the finite schedule returns an empty items array. An installment outside the valid range returns 422; no application is changed. Remaining principal at zero installments is original principal, and at the final installment it is zero.

The response includes:

- `algorithm_version`, `rounding_policy`, `currency` and canonical `inputs`.
- `summary`: regular EMI, final installment/adjustment, separate theoretical and scheduled repayment/interest, fee, net disbursement and scheduled cost.
- `affordability`: budget indication/reasons, existing/projected DTI, band, disposable income, annual loan-to-income and maximum regular payment.
- `effective_cost`: convention, monthly/annual effective percentage strings and the explicit non-APR flag.
- `schedule`: `{items, page, page_size, total}`; `remaining_principal`: `{after_installment, amount}`.
- Source/revision metadata, `stored_at_submission`, warnings and `assessment_available=false`.

The owned endpoint also returns an ETag for the current loan revision. It serializes its read using the established actor/loan/product lock order so concurrent draft writes cannot mix an old loan revision with new financial inputs. Calculating alone creates no lifecycle transition or terms acceptance.

Common failures are 401 `unauthenticated`, 403 `forbidden`/`csrf_rejected`, 404 `not_found`, 409 `product_unavailable`/`calculation_unavailable`, and 422 `validation_error`/`incomplete_calculation`/`invalid_installment`. Save product, amount, tenure and all three declared financial values before calculating an owned draft. Reload after a revision mismatch rather than treating a previous estimate as current.

## Sources, snapshots and compatibility

| `input_source` | Meaning |
| --- | --- |
| `SCENARIO` | The submitted illustrative calculator values; no application changed. |
| `SAVED_DRAFT` | Saved application inputs and its active published product, without a retained submission calculation. |
| `FROZEN_SUBMISSION` | The exact complete result saved with a new submission; `stored_at_submission=true`. |
| `LEGACY_SUBMISSION_RECOMPUTED` | A current-method result calculated from older frozen submission inputs; `stored_at_submission=false`. |

New submission schema version 2 adds `submission_snapshot.financial_calculation`. It retains the complete inputs, algorithm version, rounding policy, summary and bounded full schedule. The snapshot is assembled before assignment and commits atomically with the existing submission/history/audit/idempotency transaction. Later profile edits, product retirement or unrelated current financial values do not recalculate that retained result. The API pages a copy of the retained schedule, leaving its stored form intact.

Older schema-version-1 submissions are not backfilled or overwritten. Their authorized calculation read uses the current engine on their frozen inputs and clearly labels the result as recomputed. Their existing idempotency response still returns its original payload, HTTP status and ETag. A read or old replay starts no assessment. No migration, historical-key rewrite or implicit resubmission is required.

## Files and independent checks

| File | Purpose |
| --- | --- |
| `backend/app/services/finance.py` | Pure versioned Decimal engine, schedule, exact threshold comparisons and effective-cost solver. |
| `backend/app/schemas/finance.py` | Strict decimal-string scenario bounds and optional financial-group validation. |
| `backend/app/api/finance.py` | Scenario/owned endpoints, schedule pagination, remaining-principal view and source/revision metadata. |
| `backend/app/services/loans.py` | Published/frozen input authority, consistent owned reads and new submission calculation snapshots. |
| `frontend/src/services/finance.ts` | Typed scenario/owned API requests and response contract. |
| `frontend/src/pages/FinancePages.tsx` | Calculator form, saved-calculation panel, repayment/budget displays, schedule and remaining-principal controls. |
| `frontend/src/pages/LoanPages.tsx` | Integration with the saved application journey and detail. |
| `backend/tests/test_finance.py` | Engine examples, constraints, boundaries and arithmetic invariants. |
| `backend/tests/test_finance_api.py` | Server authority, security, saved/frozen/legacy behavior and API integration. |
| `qa/fixtures/finance_oracle.py` | Independent exact Fraction discounted-cashflow payment oracle and integer-cent schedule expectations. |
| `qa/tests/auth/test_finance.py` | Independent HTTP scenarios, DTI/budget/type/pagination checks and retained/recomputed result behavior. |
| `qa/tests/frontend/test_finance_pages.py` | Server/visible-result agreement, stale result clearing, mobile/zero-income/final-payment and submitted result journeys. |
| `scripts/verify-phase6.ps1` | Integrated local gate with separate Phase 6 artifacts. |

The independent QA oracle sums discounted unit cashflows to derive a payment, rather than copying the production closed-form expression. It uses exact Fraction interest and integer cents for schedule expectations, explicit simple fixtures, and discounted actual payments to check the disclosed effective rate. This helps avoid a test merely repeating the implementation's arithmetic. Which checks actually ran, their outcomes and retained failures are recorded separately in the verification record.

Python's [Decimal reference](https://docs.python.org/3.13/library/decimal.html) explains configurable precision, contexts and quantization used by the implementation. The CFPB's [amortization explanation](https://www.consumerfinance.gov/ask-cfpb/what-is-amortization-and-how-could-it-affect-my-auto-loan-en-771/) explains allocation between interest and principal. The precise posting, thresholds, fee/timing and effective-cost rules in this guide are this project's educational conventions.

Document upload and synthetic provider verification remain Phase 7. Credit/risk rules, assessment and decision execution remain Phase 8. Irregular dates, regulatory APR, early repayment, penalties, commercial product fees and real lending remain outside this calculation model.
