import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Alert, Badge, Button, Card, EmptyState, Input, PageHeader } from '../components/ui'
import { errorMessage } from '../services/api'
import { calculateScenario, getLoanCalculation, type Calculation, type Scenario } from '../services/finance'
import { inr } from '../services/loans'

const moneyPattern = '(?:0|[1-9][0-9]*)(?:\\.[0-9]{1,2})?'
const ratePattern = '(?:0|[1-9][0-9]*)(?:\\.[0-9]{1,4})?'

/** Formatting preserves the server's decimal strings, including signed budget values. */
function money(value: string | null): string {
  if (value === null) return 'Not available'
  return value.startsWith('-') ? `−${inr(value.slice(1))}` : inr(value)
}

function decimal(value: string | null, suffix = ''): string {
  if (value === null) return 'Not available'
  const trimmed = value.includes('.') ? value.replace(/0+$/, '').replace(/\.$/, '') : value
  return `${trimmed}${suffix}`
}

const budgetLabels = {
  NOT_PROVIDED: 'Budget inputs not provided',
  ZERO_INCOME_REVIEW: 'Zero income requires review',
  WITHIN_DEMO_LIMITS: 'Within demonstration budget limits',
  OUTSIDE_DEMO_LIMITS: 'Outside demonstration budget limits',
}

function sourceLabel(result: Calculation): string {
  if (result.input_source === 'SCENARIO') return 'Illustrative scenario. No application is changed.'
  if (result.input_source === 'FROZEN_SUBMISSION') return 'Calculation saved with the recorded submission.'
  if (result.input_source === 'LEGACY_SUBMISSION_RECOMPUTED') return 'New calculation from the original recorded inputs.'
  return `Saved draft revision ${result.loan_row_version} · published product version ${result.product_version}.`
}

function CalculationResults({ result, busy, onPage, onRemaining }: {
  result: Calculation
  busy: boolean
  onPage: (page: number) => void
  onRemaining: (installments: number) => void
}) {
  const [paid, setPaid] = useState(String(result.remaining_principal.after_installment))
  useEffect(() => { setPaid(String(result.remaining_principal.after_installment)) }, [result.remaining_principal.after_installment])
  const summary = result.summary
  const budget = result.affordability
  const lastPage = Math.max(1, Math.ceil(result.schedule.total / result.schedule.page_size))
  return <div className="page-stack finance-results" aria-busy={busy || undefined}>
    <p className="body-muted finance-source">{sourceLabel(result)}</p>
    {result.input_source === 'LEGACY_SUBMISSION_RECOMPUTED' && <Alert variant="info">This submission predates saved calculations. These estimates use the current calculation method; the original submission and its replay are unchanged.</Alert>}
    <div className="summary-grid finance-summary">
      <div className="metric"><p className="metric-label">Regular monthly EMI</p><output className="metric-value" aria-label="Regular monthly EMI">{money(summary.emi)}</output><p className="metric-note">At {decimal(result.inputs.annual_interest_rate, '%')} annual interest for {result.inputs.tenure_months} months.</p></div>
      <div className="metric"><p className="metric-label">Final installment</p><output className="metric-value" aria-label="Final installment">{money(summary.final_installment)}</output><p className="metric-note">Adjusted to clear the remaining principal.</p></div>
      <div className="metric"><p className="metric-label">Scheduled total repayment</p><output className="metric-value" aria-label="Scheduled total repayment">{money(summary.scheduled_total_repayment)}</output><p className="metric-note">Sum of the rounded schedule payments.</p></div>
    </div>
    {result.warnings.includes('FINAL_PAYMENT_EXCEEDS_REGULAR') ? <Alert variant="info">The final installment exceeds the regular EMI. Plan for the final amount shown; the adjustment can be substantial.</Alert> : result.warnings.includes('FINAL_INSTALLMENT_ADJUSTED') && <Alert variant="info">The final installment differs from the regular EMI so the schedule closes at zero.</Alert>}
    <div className="two-column finance-details">
      <section aria-label="Repayment and costs"><h3>Repayment and costs</h3><dl className="key-value-list">
        <div><dt>Principal</dt><dd>{money(result.inputs.principal)}</dd></div>
        <div><dt>Scheduled interest</dt><dd>{money(summary.scheduled_total_interest)}</dd></div>
        <div><dt>Upfront processing fee ({decimal(result.inputs.processing_fee_percent, '%')})</dt><dd>{money(summary.processing_fee)}</dd></div>
        <div><dt>Net disbursement</dt><dd>{money(summary.net_disbursement)}</dd></div>
        <div><dt>Scheduled interest plus fee</dt><dd>{money(summary.scheduled_total_cost)}</dd></div>
        <div><dt>Estimated annual effective cost</dt><dd>{decimal(result.effective_cost.annual_effective_rate_percent, '%')}</dd></div>
      </dl><p className="body-muted finance-note">The fee is deducted upfront; payments occur at month end. No other charges are included. The effective cost is an educational cash-flow estimate, not a regulatory APR.</p></section>
      <section aria-label="Declared monthly budget"><h3>Declared monthly budget</h3><Badge tone={budget.status === 'WITHIN_DEMO_LIMITS' ? 'info' : 'neutral'}>{budgetLabels[budget.status]}</Badge><dl className="key-value-list">
        <div><dt>Existing DTI</dt><dd>{decimal(budget.existing_dti_percent, '%')}</dd></div>
        <div><dt>Projected DTI</dt><dd><output aria-label="Projected DTI">{decimal(budget.projected_dti_percent, '%')}</output></dd></div>
        <div><dt>Projected DTI band</dt><dd>{budget.projected_dti_band ? `${budget.projected_dti_band.toLowerCase()} DTI` : 'Not available'}</dd></div>
        <div><dt>Disposable income after EMI</dt><dd>{money(budget.disposable_monthly_income)}</dd></div>
        <div><dt>Maximum payment within demo limits</dt><dd>{money(budget.max_affordable_monthly_payment)}</dd></div>
        <div><dt>Annual loan-to-income ratio</dt><dd>{decimal(budget.annual_loan_to_income_ratio, '×')}</dd></div>
      </dl><p className="body-muted finance-note">{budget.status === 'NOT_PROVIDED' ? 'Enter income, debt and expenses together to calculate the budget and DTI.' : budget.status === 'ZERO_INCOME_REVIEW' ? 'DTI and loan-to-income ratios are undefined when income is zero. No eligibility outcome is produced.' : 'The budget check compares the regular EMI with declared disposable income and a 50% projected DTI limit. A DTI band is not a loan decision.'}</p></section>
    </div>
    <details className="finance-assumptions"><summary>Calculation assumptions and theoretical estimate</summary><div className="form-stack"><p>Interest is calculated monthly on the opening principal and rounded to two decimal places. Each payment reduces interest first, then principal. The final payment clears the balance. Regular payments and final adjustments can differ from a formula-only estimate.</p><dl className="key-value-list"><div><dt>Theoretical total repayment</dt><dd>{money(summary.estimated_total_repayment)}</dd></div><div><dt>Theoretical total interest</dt><dd>{money(summary.estimated_total_interest)}</dd></div><div><dt>Final adjustment from regular EMI</dt><dd>{money(summary.final_adjustment)}</dd></div><div><dt>Calculation version</dt><dd>{result.algorithm_version}</dd></div></dl><p className="body-muted">Use the scheduled totals above to reconcile the displayed installments. A zero processing fee means no fee was assumed for this estimate.</p></div></details>
    <section aria-label="Remaining principal"><h3>Remaining principal</h3><form className="finance-remaining" onSubmit={event => { event.preventDefault(); onRemaining(Number(paid)) }}><Input label="Payments made" type="number" min={0} max={result.inputs.tenure_months} step={1} required value={paid} onChange={event => setPaid(event.target.value)} /><Button type="submit" variant="secondary" disabled={busy}>Show remaining principal</Button></form><p>After {result.remaining_principal.after_installment} payment{result.remaining_principal.after_installment === 1 ? '' : 's'}: <output className="finance-balance" aria-label="Remaining principal amount">{money(result.remaining_principal.amount)}</output></p></section>
    <section aria-label="Amortization"><h3>Monthly amortization schedule</h3><div className="table-wrap finance-schedule"><table className="data-table"><caption className="sr-only">Monthly amortization schedule</caption><thead><tr><th scope="col">Month</th><th scope="col">Opening principal</th><th scope="col">Payment</th><th scope="col">Interest</th><th scope="col">Principal paid</th><th scope="col">Closing principal</th></tr></thead><tbody>{result.schedule.items.map(row => <tr key={row.installment}><th scope="row">{row.installment}</th><td>{money(row.opening_principal)}</td><td>{money(row.payment)}</td><td>{money(row.interest)}</td><td>{money(row.principal)}</td><td>{money(row.closing_principal)}</td></tr>)}</tbody></table></div><div className="pagination"><Button variant="secondary" disabled={busy || result.schedule.page <= 1} onClick={() => onPage(result.schedule.page - 1)}>Previous installments</Button><span>Page {result.schedule.page} of {lastPage}</span><Button variant="secondary" disabled={busy || result.schedule.page >= lastPage} onClick={() => onPage(result.schedule.page + 1)}>Next installments</Button></div></section>
    <p className="body-muted finance-note">Estimates use declared synthetic inputs. Assessment, eligibility decisions and loan offers remain unavailable.</p>
  </div>
}

export function LoanCalculationPanel({ loanId, version, dirty = false, disabled = false }: {
  loanId: string
  version: number
  dirty?: boolean
  disabled?: boolean
}) {
  const [result, setResult] = useState<Calculation | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const generation = useRef(0)
  useEffect(() => {
    generation.current += 1
    setResult(null); setError(''); setBusy(false)
    return () => { generation.current += 1 }
  }, [loanId, version, dirty])
  async function load(page = 1, installments = 0) {
    if (dirty || disabled) return
    const attempt = ++generation.current
    setBusy(true); setError('')
    try {
      const calculated = await getLoanCalculation(loanId, page, installments)
      if (attempt !== generation.current) return
      if (calculated.loan_row_version !== version) {
        setResult(null); setError('This application changed. Reload the saved application before calculating again.')
      } else setResult(calculated)
    } catch (failure) { if (attempt === generation.current) setError(errorMessage(failure)) }
    finally { if (attempt === generation.current) setBusy(false) }
  }
  const visibleResult = !dirty && result?.loan_id === loanId && result.loan_row_version === version ? result : null
  return <Card title="Financial calculation" description="Server-generated estimates from the saved product, amount, tenure and declared finances.">
    <div className="page-stack">
      {dirty && <Alert variant="info">Save your draft changes before calculating. Previous estimates have been cleared.</Alert>}
      {error && <Alert variant="error">{error}</Alert>}
      <div className="form-actions"><Button variant="secondary" busy={busy} disabled={dirty || disabled} onClick={() => { void load() }}>{visibleResult ? 'Recalculate saved application' : 'Calculate saved application'}</Button></div>
      {visibleResult && <CalculationResults result={visibleResult} busy={busy || disabled} onPage={page => { void load(page, visibleResult.remaining_principal.after_installment) }} onRemaining={installments => { void load(visibleResult.schedule.page, installments) }} />}
    </div>
  </Card>
}

const emptyScenario = { principal: '', annual_interest_rate: '', tenure_months: '', monthly_income: '', existing_monthly_debt: '', monthly_expenses: '', processing_fee_percent: '0.0000' }

export function EmiCalculatorPage() {
  const [form, setForm] = useState(emptyScenario)
  const [result, setResult] = useState<Calculation | null>(null)
  const [body, setBody] = useState<Scenario | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const generation = useRef(0)
  useEffect(() => () => { generation.current += 1 }, [])
  function change(field: keyof typeof emptyScenario, value: string) {
    generation.current += 1
    setForm(current => ({ ...current, [field]: value })); setResult(null); setBody(null); setError('')
  }
  const hasBudget = [form.monthly_income, form.existing_monthly_debt, form.monthly_expenses].some(value => value.trim() !== '')
  async function load(scenario: Scenario, page = 1, installments = 0) {
    const attempt = ++generation.current
    setBusy(true); setError('')
    try {
      const calculated = await calculateScenario(scenario, page, installments)
      if (attempt === generation.current) { setResult(calculated); setBody(scenario) }
    } catch (failure) { if (attempt === generation.current) setError(errorMessage(failure)) }
    finally { if (attempt === generation.current) setBusy(false) }
  }
  function submit(event: FormEvent) {
    event.preventDefault()
    if (hasBudget && [form.monthly_income, form.existing_monthly_debt, form.monthly_expenses].some(value => value.trim() === '')) {
      setError('Enter income, debt and expenses together, or leave all three blank.'); return
    }
    const scenario = {
      principal: form.principal.trim(), annual_interest_rate: form.annual_interest_rate.trim(), tenure_months: Number(form.tenure_months),
      monthly_income: hasBudget ? form.monthly_income.trim() : null,
      existing_monthly_debt: hasBudget ? form.existing_monthly_debt.trim() : null,
      monthly_expenses: hasBudget ? form.monthly_expenses.trim() : null,
      processing_fee_percent: form.processing_fee_percent.trim(),
    }
    void load(scenario)
  }
  return <div className="page-stack"><PageHeader eyebrow="EXPLORE A SCENARIO" title="EMI calculator" description="Compare repayments and a declared monthly budget using server-authoritative decimal calculations." />
    <Alert variant="info">This calculator explores synthetic scenarios. It does not create an application, change a published rate or produce an eligibility decision.</Alert>
    <Card title="Scenario inputs" description="Enter an illustrative annual rate here. Saved application estimates use their published product rate."><form className="form-stack" onSubmit={submit}>
      {error && <Alert variant="error">{error}</Alert>}
      <fieldset disabled={busy}><legend className="sr-only">Scenario inputs</legend><div className="field-row"><Input label="Principal (INR)" inputMode="decimal" required pattern={moneyPattern} maxLength={19} placeholder="120000.00" hint="Demonstration range: INR 10,000–5,000,000." value={form.principal} onChange={event => change('principal', event.target.value)} /><Input label="Annual interest rate (%)" inputMode="decimal" required pattern={ratePattern} maxLength={8} placeholder="12.0000" hint="0–100%, with up to four decimal places." value={form.annual_interest_rate} onChange={event => change('annual_interest_rate', event.target.value)} /><Input label="Tenure (months)" type="number" required min={1} max={360} step={1} value={form.tenure_months} onChange={event => change('tenure_months', event.target.value)} /><Input label="Upfront processing fee (%)" inputMode="decimal" required pattern={ratePattern} maxLength={6} hint="0–5%. Zero means no fee is assumed." value={form.processing_fee_percent} onChange={event => change('processing_fee_percent', event.target.value)} /></div>
        <h3 className="finance-budget-heading">Optional declared monthly budget</h3><p className="body-muted">Provide all three monthly figures together, or leave them blank. Zero income is accepted and produces undefined DTI ratios.</p><div className="finance-budget-fields">{([['monthly_income', 'Monthly income (INR)'], ['existing_monthly_debt', 'Existing monthly debt (INR)'], ['monthly_expenses', 'Monthly expenses (INR)']] as const).map(([field, label]) => <Input key={field} label={label} inputMode="decimal" required={hasBudget} pattern={moneyPattern} maxLength={19} value={form[field]} onChange={event => change(field, event.target.value)} />)}</div>
      </fieldset><div className="form-actions"><Button type="submit" busy={busy}>Calculate scenario</Button></div>
    </form></Card>
    {result && body ? <Card title="Repayment estimate"><CalculationResults result={result} busy={busy} onPage={page => { void load(body, page, result.remaining_principal.after_installment) }} onRemaining={installments => { void load(body, result.schedule.page, installments) }} /></Card> : <Card><EmptyState title="Explore your repayment schedule" description="Enter a scenario to see the monthly EMI, final installment, schedule and optional budget comparison." /></Card>}
  </div>
}
