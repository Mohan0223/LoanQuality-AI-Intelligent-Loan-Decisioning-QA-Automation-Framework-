import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useAuth } from '../auth/AuthProvider'
import { Alert, Badge, Button, Card, EmptyState, Input, PageHeader, Spinner } from '../components/ui'
import { ApiError, errorMessage } from '../services/api'
import * as loans from '../services/loans'
import { LoanCalculationPanel } from './FinancePages'

const nullable = (value: string) => value.trim() || null
const integer = (value: string) => value === '' ? null : Number(value)
const stateLabel = (value: string) => value.replaceAll('_', ' ').toLowerCase().replace(/^./, letter => letter.toUpperCase())
function StateBadge({ state }: { state: string }) { return <Badge tone={state === 'APPROVED' ? 'success' : state === 'SUBMITTED' ? 'info' : ['WITHDRAWN', 'REJECTED', 'MANUAL_REVIEW', 'PROCESSING_ERROR'].includes(state) ? 'warning' : 'neutral'}>{stateLabel(state)}</Badge> }
function Failure({ error, retry }: { error: unknown; retry: () => void }) { return <Card><Alert variant="error">{errorMessage(error)}</Alert><Button variant="secondary" onClick={retry}>Reload application</Button></Card> }

export function ProductsPage() {
  const { user } = useAuth()
  const query = useQuery({ queryKey: ['products', user?.user_id], queryFn: loans.getProducts })
  const applicant = user?.roles.includes('APPLICANT') && user.permissions.includes('loan:create')
  return <div className="page-stack"><PageHeader eyebrow="LOAN CATALOG" title="Loan products" description="Explore the current demonstration products and their published limits." />
    <Alert variant="info">These are synthetic products. Published rates are not an offer. Use the calculator to explore repayments; new submissions can run a controlled mock assessment.</Alert>
    {query.isPending ? <Spinner label="Loading products…" /> : query.isError ? <Failure error={query.error} retry={() => { void query.refetch() }} /> : <div className="loan-product-grid">{query.data.items.map(product => <Card key={product.id} title={product.name} description={product.description}>
      <div className="page-stack"><p className="loan-rate">{product.annual_interest_rate.replace(/0+$/, '').replace(/\.$/, '')}% <span>annual rate</span></p><dl className="key-value-list"><div><dt>Amount range</dt><dd>{loans.inr(product.minimum_amount)} – {loans.inr(product.maximum_amount)}</dd></div><div><dt>Tenure</dt><dd>{product.minimum_tenure_months}–{product.maximum_tenure_months} months</dd></div><div><dt>Product version</dt><dd>{product.version}</dd></div></dl><p className="body-muted">Credit criteria and document evidence are assessed in a later release. Your declared score is not a verified assessment.</p>{applicant && <Link className="button button-primary" to={`/applications/new?product=${product.id}`}>Choose {product.name}</Link>}</div>
    </Card>)}</div>}
  </div>
}

export function ApplicationsPage() {
  const { user } = useAuth()
  const [page, setPage] = useState(1)
  const [status, setStatus] = useState('')
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('')
  const query = useQuery({ queryKey: ['loans', user?.user_id, page, status, filter], queryFn: () => loans.listLoans(page, 10, status, filter) })
  return <div className="page-stack"><PageHeader eyebrow="YOUR LOAN JOURNEY" title="Applications" description="Save drafts, review recorded applications and follow their history." action={<Link className="button button-primary" to="/applications/new">New application</Link>} />
    <Card><form className="loan-filters" onSubmit={event => { event.preventDefault(); setPage(1); setFilter(search) }}><Input label="Application reference" value={search} maxLength={100} onChange={event => setSearch(event.target.value)} /><label className="field"><span>Application status</span><select aria-label="Application status" value={status} onChange={event => { setStatus(event.target.value); setPage(1) }}><option value="">All statuses</option>{['DRAFT', 'SUBMITTED', 'VALIDATING', 'KYC_PENDING', 'RISK_ASSESSMENT', 'FRAUD_CHECK', 'DECISION_PENDING', 'MANUAL_REVIEW', 'APPROVED', 'REJECTED', 'WITHDRAWN', 'PROCESSING_ERROR'].map(state => <option key={state} value={state}>{stateLabel(state)}</option>)}</select></label><Button type="submit" variant="secondary">Search applications</Button></form></Card>
    {query.isPending ? <Spinner label="Loading applications…" /> : query.isError ? <Failure error={query.error} retry={() => { void query.refetch() }} /> : <Card title="Your applications" description={`${query.data.total} matching application${query.data.total === 1 ? '' : 's'}`}>
      {query.data.items.length === 0 ? <EmptyState title="No applications found" description="Start a draft or adjust your filters."><Link className="button button-primary" to="/applications/new">Start application</Link></EmptyState> : <div className="table-wrap"><table className="data-table"><caption className="sr-only">Your owned loan applications</caption><thead><tr><th>Reference</th><th>Product</th><th>Amount</th><th>Status</th><th>Last updated</th></tr></thead><tbody>{query.data.items.map(loan => <tr key={loan.id}><td><Link className="loan-reference" to={`/applications/${loan.id}`}>{loan.application_number}</Link></td><td>{loan.loan_product?.name || 'Not selected'}</td><td>{loans.inr(loan.requested_amount)}</td><td><StateBadge state={loan.status} /></td><td>{new Date(loan.updated_at).toLocaleDateString()}</td></tr>)}</tbody></table></div>}
      <div className="pagination"><Button variant="secondary" disabled={page === 1 || query.isFetching} onClick={() => setPage(value => value - 1)}>Previous</Button><span>Page {page}</span><Button variant="secondary" disabled={page * 10 >= query.data.total || query.isFetching} onClick={() => setPage(value => value + 1)}>Next</Button></div>
    </Card>}
  </div>
}

export function NewApplicationPage() {
  const { user } = useAuth()
  const [parameters] = useSearchParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const products = useQuery({ queryKey: ['products', user?.user_id], queryFn: loans.getProducts })
  const [product, setProduct] = useState(parameters.get('product') || '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const attempt = useRef<{ key: string; product: string | null } | null>(null)
  async function start() {
    setBusy(true); setError('')
    if (!attempt.current) attempt.current = { key: crypto.randomUUID(), product: product || null }
    try {
      const created = await loans.createLoan(attempt.current.product, attempt.current.key)
      await queryClient.invalidateQueries({ queryKey: ['loans'] })
      navigate(`/applications/${created.id}/edit`, { replace: true })
    } catch (failure) {
      setError(errorMessage(failure))
      if (failure instanceof ApiError && failure.status > 0 && failure.status < 500) { attempt.current = null; setPending(false) }
      else setPending(true)
    } finally { setBusy(false) }
  }
  return <div className="page-stack"><PageHeader eyebrow="NEW APPLICATION" title="Start an application" description="Create a draft first. Save your progress and return whenever you need." />
    <Card title="Choose your starting point"><div className="form-stack">
      <Alert variant="info">Use synthetic applicant information only. Creating a draft does not submit an application or start an assessment.</Alert>
      {error && <Alert variant="error">{error}</Alert>}
      {pending && <Alert variant="info">The request may have completed. Keep this page open to retry the same request, or check your applications before creating another draft.</Alert>}
      <label className="field"><span>Loan product</span><select aria-label="Loan product" value={product} disabled={busy || pending || !products.isSuccess} onChange={event => setProduct(event.target.value)}><option value="">Choose a product later</option>{products.data?.items.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}</select></label>
      {products.isError && <Alert variant="error">{errorMessage(products.error)}</Alert>}
      <div className="form-actions"><Button busy={busy} disabled={!products.isSuccess} onClick={() => { void start() }}>{pending ? 'Retry draft creation' : 'Start application'}</Button><Link className="inline-link" to="/applications">View applications</Link></div>
    </div></Card>
  </div>
}

interface PersonForm { date_of_birth: string; employment_type: string; employment_months: string; synthetic_phone: string; synthetic_address_reference: string }
function personForm(profile: loans.ApplicantProfile): PersonForm { return { date_of_birth: profile.date_of_birth || '', employment_type: profile.employment_type || '', employment_months: profile.employment_months == null ? '' : String(profile.employment_months), synthetic_phone: profile.synthetic_phone || '', synthetic_address_reference: profile.synthetic_address_reference || '' } }
function personPatch(person: PersonForm): loans.ProfilePatch { return { date_of_birth: nullable(person.date_of_birth), employment_type: nullable(person.employment_type), employment_months: integer(person.employment_months), synthetic_phone: nullable(person.synthetic_phone), synthetic_address_reference: nullable(person.synthetic_address_reference) } }
function PersonFields({ value, set }: { value: PersonForm; set: (value: PersonForm) => void }) {
  return <div className="form-stack"><Input label="Date of birth" type="date" required hint="The demonstration accepts ages 18–75, calculated using the UTC date." value={value.date_of_birth} onChange={event => set({ ...value, date_of_birth: event.target.value })} />
    <label className="field"><span>Employment type</span><select aria-label="Employment type" required value={value.employment_type} onChange={event => set({ ...value, employment_type: event.target.value })}><option value="">Select employment</option>{['SALARIED', 'SELF_EMPLOYED', 'STUDENT', 'UNEMPLOYED', 'RETIRED'].map(type => <option key={type} value={type}>{stateLabel(type)}</option>)}</select></label>
    <Input label="Employment months" type="number" min={0} max={1200} step={1} required value={value.employment_months} onChange={event => set({ ...value, employment_months: event.target.value })} />
    <Input label="Synthetic phone reference" required maxLength={20} pattern="SYN-PHONE-[A-Z0-9][A-Z0-9-]*" hint="Example: SYN-PHONE-DEMO1. Do not enter a real phone number." value={value.synthetic_phone} onChange={event => set({ ...value, synthetic_phone: event.target.value })} />
    <Input label="Synthetic address reference" required maxLength={100} pattern="SYN-ADDR-[A-Z0-9][A-Z0-9-]*" hint="Example: SYN-ADDR-DEMO1. Do not enter a real address." value={value.synthetic_address_reference} onChange={event => set({ ...value, synthetic_address_reference: event.target.value })} />
  </div>
}

export function ApplicantProfilePage() {
  const { user } = useAuth()
  const query = useQuery({ queryKey: ['applicant-profile', user?.user_id], queryFn: loans.getApplicantProfile, refetchOnReconnect: false })
  return <div className="page-stack"><PageHeader eyebrow="APPLICANT DETAILS" title="Applicant profile" description="Declared synthetic details used by your drafts. Recorded submissions keep their own snapshot." />{query.isPending ? <Spinner label="Loading applicant profile…" /> : query.isError ? <Failure error={query.error} retry={() => { void query.refetch() }} /> : <ProfileEditor key={user?.user_id} initial={query.data} />}</div>
}
function ProfileEditor({ initial }: { initial: loans.ApplicantProfile }) {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const [profile, setProfile] = useState(initial)
  const [form, setForm] = useState(personForm(initial))
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [success, setSuccess] = useState('')
  return <Card title="Synthetic applicant details"><form className="form-stack" noValidate onSubmit={event => { event.preventDefault(); setBusy(true); setError(''); setSuccess(''); void loans.saveApplicantProfile(personPatch(form), profile.row_version).then(updated => { setProfile(updated); setForm(personForm(updated)); setSuccess('Applicant profile saved.'); queryClient.setQueryData(['applicant-profile', user?.user_id], updated) }).catch(failure => setError(errorMessage(failure))).finally(() => setBusy(false)) }}>
    {error && <Alert variant="error">{error}</Alert>}{success && <Alert variant="success">{success}</Alert>}
    <fieldset disabled={busy}><legend className="sr-only">Applicant profile fields</legend><PersonFields value={form} set={setForm} /></fieldset><div className="form-actions"><Button type="submit" busy={busy}>Save applicant profile</Button><Button variant="secondary" disabled={busy} onClick={() => window.location.reload()}>Reload profile</Button></div>
  </form></Card>
}

const steps = ['Applicant details', 'Financial profile', 'Loan requirements', 'Synthetic KYC', 'Review and submit']
export function EditApplicationPage() {
  const { id = '' } = useParams()
  const { user } = useAuth()
  const query = useQuery({ queryKey: ['loan', user?.user_id, id], queryFn: () => loans.getLoan(id), enabled: Boolean(id), refetchOnReconnect: false })
  if (query.isPending) return <Spinner label="Loading draft…" />
  if (query.isError) return <Failure error={query.error} retry={() => { void query.refetch() }} />
  if (query.data.status !== 'DRAFT') return <Card><EmptyState title="This application is read-only" description="Only a draft can be edited."><Link className="button button-primary" to={`/applications/${id}`}>View application</Link></EmptyState></Card>
  return <DraftEditor key={id} initial={query.data} />
}

function DraftEditor({ initial }: { initial: loans.Loan }) {
  const { user } = useAuth()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [current, setCurrent] = useState(initial)
  const [profile, setProfile] = useState(initial.applicant_profile)
  const [person, setPerson] = useState(personForm(initial.applicant_profile))
  const [financial, setFinancial] = useState({ monthly_income: initial.financial_profile.monthly_income || '', existing_monthly_debt: initial.financial_profile.existing_monthly_debt || '', monthly_expenses: initial.financial_profile.monthly_expenses || '', declared_credit_score: initial.financial_profile.declared_credit_score == null ? '' : String(initial.financial_profile.declared_credit_score) })
  const [productId, setProductId] = useState(initial.loan_product?.id || '')
  const [amount, setAmount] = useState(initial.requested_amount || ''), [tenure, setTenure] = useState(initial.tenure_months == null ? '' : String(initial.tenure_months))
  const [purpose, setPurpose] = useState(initial.purpose || ''), [reference, setReference] = useState(initial.synthetic_kyc_reference || '')
  const [step, setStep] = useState(0), [accepted, setAccepted] = useState(false), [busy, setBusy] = useState(false)
  const [error, setError] = useState(''), [success, setSuccess] = useState(''), [dirty, setDirty] = useState(false)
  const [validation, setValidation] = useState<loans.Validation | null>(null)
  const [pending, setPending] = useState(false)
  const form = useRef<HTMLFormElement>(null)
  const submitAttempt = useRef<{ key: string; version: number } | null>(null)
  const products = useQuery({ queryKey: ['products', user?.user_id], queryFn: loans.getProducts })
  const product = products.data?.items.find(item => item.id === productId) || (initial.loan_product?.id === productId ? initial.loan_product : null)
  useEffect(() => {
    if (!dirty) return
    const leave = (event: BeforeUnloadEvent) => { event.preventDefault() }
    window.addEventListener('beforeunload', leave)
    return () => window.removeEventListener('beforeunload', leave)
  }, [dirty])
  function changed(operation: () => void) { operation(); setDirty(true); setSuccess(''); setValidation(null) }
  async function persist() {
    const nextProfile = personPatch(person)
    const oldProfile = personPatch(personForm(profile))
    if (JSON.stringify(nextProfile) !== JSON.stringify(oldProfile)) {
      const savedProfile = await loans.saveApplicantProfile(nextProfile, profile.row_version)
      setProfile(savedProfile)
      queryClient.setQueryData(['applicant-profile', user?.user_id], savedProfile)
    }
    const saved = await loans.saveLoan(current.id, {
      ...(productId !== (current.loan_product?.id || '') ? { loan_product_id: productId || null } : {}), requested_amount: nullable(amount), tenure_months: integer(tenure), purpose: nullable(purpose),
      synthetic_kyc_reference: nullable(reference), financial_profile: { monthly_income: nullable(financial.monthly_income), existing_monthly_debt: nullable(financial.existing_monthly_debt), monthly_expenses: nullable(financial.monthly_expenses), declared_credit_score: integer(financial.declared_credit_score) },
    }, current.row_version)
    setCurrent(saved); setProfile(saved.applicant_profile); setPerson(personForm(saved.applicant_profile)); setDirty(false)
    queryClient.setQueryData(['loan', user?.user_id, saved.id], saved)
    await queryClient.invalidateQueries({ queryKey: ['loans'] })
    return saved
  }
  async function run(operation: () => Promise<void>) {
    setBusy(true); setError(''); setSuccess('')
    try { await operation() } catch (failure) { setError(errorMessage(failure)) }
    finally { setBusy(false) }
  }
  async function submit() {
    if (!accepted) { setError('Accept the demonstration application terms before submitting.'); return }
    await run(async () => {
      if (!submitAttempt.current) {
        const saved = await persist()
        const checked = await loans.validateLoan(saved.id)
        setValidation(checked)
        if (!checked.valid) return
        submitAttempt.current = { key: crypto.randomUUID(), version: saved.row_version }
      }
      try {
        const result = await loans.submitLoan(current.id, submitAttempt.current.version, submitAttempt.current.key)
        setDirty(false); await queryClient.invalidateQueries({ queryKey: ['loan'] }); await queryClient.invalidateQueries({ queryKey: ['loans'] })
        navigate(`/applications/${result.id}`, { replace: true })
      } catch (failure) {
        if (failure instanceof ApiError && failure.code === 'assessment_unavailable') {
          submitAttempt.current = null; setPending(false); setDirty(false)
          await queryClient.invalidateQueries({ queryKey: ['loan'] }); await queryClient.invalidateQueries({ queryKey: ['loans'] })
          navigate(`/applications/${current.id}`, { replace: true }); return
        }
        if (failure instanceof ApiError && failure.status > 0 && failure.status < 500) { submitAttempt.current = null; setPending(false) }
        else setPending(true)
        throw failure
      }
    })
  }
  let content: ReactNode
  if (step === 0) content = <PersonFields value={person} set={value => changed(() => setPerson(value))} />
  else if (step === 1) content = <div className="form-stack">{([['monthly_income', 'Monthly income (INR)'], ['existing_monthly_debt', 'Existing monthly debt (INR)'], ['monthly_expenses', 'Monthly expenses (INR)']] as const).map(([field, label]) => <Input key={field} label={label} inputMode="decimal" required pattern="(?:0|[1-9][0-9]*)(?:\.[0-9]{1,2})?" maxLength={19} hint="Use a nonnegative decimal with at most two decimal places." value={financial[field]} onChange={event => changed(() => setFinancial({ ...financial, [field]: event.target.value }))} />)}<Input label="Declared credit score" type="number" min={300} max={900} step={1} required hint="300–900. This declaration is not a verified credit assessment." value={financial.declared_credit_score} onChange={event => changed(() => setFinancial({ ...financial, declared_credit_score: event.target.value }))} /></div>
  else if (step === 2) content = <div className="form-stack"><label className="field"><span>Loan product</span><select aria-label="Loan product" required value={productId} onChange={event => changed(() => setProductId(event.target.value))}><option value="">Select a current product</option>{products.data?.items.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}</select></label>{products.isError && <Alert variant="error">{errorMessage(products.error)}</Alert>}{product && <p className="body-muted">{loans.inr(product.minimum_amount)}–{loans.inr(product.maximum_amount)} · {product.minimum_tenure_months}–{product.maximum_tenure_months} months · published rate {product.annual_interest_rate}%</p>}<Input label="Requested amount (INR)" inputMode="decimal" required pattern="(?:0|[1-9][0-9]*)(?:\.[0-9]{1,2})?" value={amount} onChange={event => changed(() => setAmount(event.target.value))} /><Input label="Tenure (months)" type="number" required min={product?.minimum_tenure_months || 6} max={product?.maximum_tenure_months || 360} step={1} value={tenure} onChange={event => changed(() => setTenure(event.target.value))} /><Input label="Loan purpose" required maxLength={255} value={purpose} onChange={event => changed(() => setPurpose(event.target.value))} /></div>
  else if (step === 3) content = <div className="form-stack"><Alert variant="info">Save your draft before opening the synthetic document workspace. Generated documents and mock verification are recorded separately from this reference.</Alert><Link className="inline-link" to={`/applications/${current.id}/kyc`}>Manage synthetic documents</Link><Input label="Synthetic KYC reference" required maxLength={100} pattern="SYN-KYC-[A-Z0-9][A-Z0-9-]*" hint="Example: SYN-KYC-DEMO1. This does not mark any document as verified." value={reference} onChange={event => changed(() => setReference(event.target.value))} /></div>
  else content = <div className="form-stack"><dl className="key-value-list"><div><dt>Applicant</dt><dd>{user?.full_name}</dd></div><div><dt>Product</dt><dd>{product?.name || 'Not selected'}</dd></div><div><dt>Requested amount</dt><dd>{loans.inr(nullable(amount))}</dd></div><div><dt>Tenure</dt><dd>{tenure || 'Not provided'} months</dd></div><div><dt>Monthly income</dt><dd>{loans.inr(nullable(financial.monthly_income))}</dd></div><div><dt>Published annual rate</dt><dd>{product?.annual_interest_rate || 'Not available'}%</dd></div></dl><Alert variant="info">Submission runs a bounded synthetic assessment using your saved application, current KYC evidence and controlled mock providers. Missing or failed KYC needs review. This is educational and makes no real credit offer.</Alert><label className="checkbox-field"><input type="checkbox" checked={accepted} disabled={pending} onChange={event => setAccepted(event.target.checked)} /><span>I accept the demonstration application terms.</span></label></div>
  return <div className="page-stack"><PageHeader eyebrow="SAVE AND RESUME" title="Loan application" description={current.application_number} action={<Link className="inline-link" to={`/applications/${current.id}`}>View saved application</Link>} /><ol className="loan-steps" aria-label="Application steps">{steps.map((title, index) => <li key={title} aria-current={step === index ? 'step' : undefined}><span>{index + 1}</span>{title}</li>)}</ol>
    {error && <Alert variant="error">{error}</Alert>}{success && <Alert variant="success">{success}</Alert>}{dirty && <Alert variant="info">Unsaved changes. Save your draft before navigating away.</Alert>}{pending && <Alert variant="info">The submission response was not confirmed. Retry the same submission or reload the application before changing it.</Alert>}
    <Card title={steps[step]}><form ref={form} className="form-stack" onSubmit={event => event.preventDefault()}><fieldset disabled={busy || pending}><legend className="sr-only">{steps[step]}</legend>{content}</fieldset></form>
      {validation && <Alert variant={validation.valid ? 'success' : 'error'}>{validation.valid ? 'Required application data is complete. This is not an assessment.' : <ul>{validation.errors.map((item, index) => <li key={`${item.field}-${index}`}><strong>{item.field.replaceAll('_', ' ')}:</strong> {item.message}</li>)}</ul>}</Alert>}
      <div className="form-actions loan-wizard-actions"><Button variant="secondary" disabled={busy || pending || step === 0} onClick={() => setStep(value => value - 1)}>Back</Button><Button variant="secondary" disabled={pending} busy={busy} onClick={() => { void run(async () => { await persist(); setSuccess('Draft saved. You can return to this application later.') }) }}>Save draft</Button>
        {step < 4 ? <Button busy={busy} disabled={pending} onClick={() => { if (form.current?.reportValidity()) void run(async () => { await persist(); setStep(value => value + 1) }) }}>Save and continue</Button> : <><Button variant="secondary" disabled={pending} busy={busy} onClick={() => { void run(async () => { const saved = await persist(); setValidation(await loans.validateLoan(saved.id)) }) }}>Validate application</Button><Button busy={busy} onClick={() => { void submit() }}>{pending ? 'Retry submission' : 'Submit application'}</Button></>}
        <Button variant="ghost" disabled={busy} onClick={() => window.location.reload()}>Reload saved draft</Button>
      </div>
    </Card>
    <LoanCalculationPanel loanId={current.id} version={current.row_version} dirty={dirty} disabled={busy || pending} />
  </div>
}

export function ApplicationDetailPage() {
  const { id = '' } = useParams()
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const [historyPage, setHistoryPage] = useState(1)
  const [reason, setReason] = useState(''), [busy, setBusy] = useState(false), [error, setError] = useState('')
  const query = useQuery({ queryKey: ['loan', user?.user_id, id], queryFn: () => loans.getLoan(id), enabled: Boolean(id), refetchOnMount: 'always' })
  const history = useQuery({ queryKey: ['loan-history', user?.user_id, id, historyPage], queryFn: () => loans.getHistory(id, historyPage), enabled: query.isSuccess })
  if (query.isPending || query.isFetching) return <Spinner label="Loading application…" />
  if (query.isError) return <Failure error={query.error} retry={() => { void query.refetch() }} />
  const loan = query.data
  async function withdraw() {
    setBusy(true); setError('')
    try { await loans.withdrawLoan(id, reason, loan.row_version); setReason(''); await queryClient.invalidateQueries({ queryKey: ['loan'] }); await queryClient.invalidateQueries({ queryKey: ['loans'] }); await queryClient.invalidateQueries({ queryKey: ['loan-history'] }) }
    catch (failure) { setError(errorMessage(failure)) }
    finally { setBusy(false) }
  }
  return <div className="page-stack"><PageHeader eyebrow="YOUR APPLICATION" title="Application details" description={loan.application_number} action={loan.status === 'DRAFT' ? <Link className="button button-primary" to={`/applications/${id}/edit`}>Continue draft</Link> : <StateBadge state={loan.status} />} />
    {error && <Alert variant="error">{error}</Alert>}{loan.status === 'SUBMITTED' && <Alert variant="info">Application recorded through the earlier record-only submission flow. No assessment has run. An assigned evaluator can inspect recovery.</Alert>}
    {loan.assessment && <Card title="Synthetic assessment"><output aria-label="Assessment outcome"><StateBadge state={loan.assessment.outcome} /></output><ul aria-label="Assessment reasons">{loan.assessment.reason_codes.map(code => <li key={code}>{stateLabel(code)}</li>)}</ul><p>Policy version {loan.assessment.policy_version} · {loan.assessment.algorithm_version}</p><p>{loan.assessment.disclaimer}</p>{loan.status === 'MANUAL_REVIEW' && <p>An authorized assigned reviewer can record a final manual decision. Until then, no final approval or rejection is recorded.</p>}</Card>}
    {loan.manual_resolution && <Card title="Manual review outcome"><output aria-label="Manual review outcome"><StateBadge state={loan.manual_resolution.outcome} /></output><p>{stateLabel(loan.manual_resolution.reason_code)}</p><p>Recorded {new Date(loan.manual_resolution.resolved_at).toLocaleString()}</p><p>{loan.manual_resolution.disclaimer}</p><p className="body-muted">The original synthetic assessment above remains preserved. Internal staff notes are not included in your application response.</p></Card>}
    {loan.assessment?.assessed_values && <Card title="Assessed values"><dl className="key-value-list"><div><dt>Mock credit score</dt><dd>{loan.assessment.assessed_values.mock_credit_score ?? 'Not available'}</dd></div><div><dt>Mock monthly income</dt><dd>{loans.inr(loan.assessment.assessed_values.mock_monthly_income)}</dd></div><div><dt>Frozen declared debt</dt><dd>{loans.inr(loan.assessment.assessed_values.declared_existing_debt)}</dd></div><div><dt>Regular monthly payment</dt><dd>{loans.inr(loan.assessment.assessed_values.monthly_payment)}</dd></div><div><dt>Assessed projected DTI</dt><dd><output aria-label="Assessed projected DTI">{loans.dtiPercent(loan.assessment.assessed_values.projected_dti_exact)}</output></dd></div><div><dt>KYC used</dt><dd>{stateLabel(loan.assessment.assessed_values.kyc_status)}</dd></div></dl><p className="body-muted">Credit and income are controlled mock facts. Existing debt is the saved applicant declaration. Displayed DTI is rounded; rules compare the exact ratio.</p></Card>}
    {loan.status === 'PROCESSING_ERROR' && <Alert variant="info">The mock assessment could not complete. No approval or rejection was recorded. An assigned evaluator can inspect the checkpoint and explicitly recover it.</Alert>}
    {['VALIDATING', 'KYC_PENDING', 'RISK_ASSESSMENT', 'FRAUD_CHECK', 'DECISION_PENDING'].includes(loan.status) && <Alert variant="info">An assessment checkpoint is recorded. Reload current status; if it remains unchanged, an assigned evaluator can inspect recovery.</Alert>}
    <div className="two-column"><Card title="Recorded details"><dl className="key-value-list"><div><dt>Status</dt><dd><StateBadge state={loan.status} /></dd></div><div><dt>Product</dt><dd>{loan.loan_product?.name || 'Not selected'}</dd></div><div><dt>Product version</dt><dd>{loan.loan_product?.version || 'Not selected'}</dd></div><div><dt>Amount</dt><dd>{loans.inr(loan.requested_amount)}</dd></div><div><dt>Tenure</dt><dd>{loan.tenure_months == null ? 'Not provided' : `${loan.tenure_months} months`}</dd></div><div><dt>Purpose</dt><dd>{loan.purpose || 'Not provided'}</dd></div><div><dt>Revision</dt><dd>{loan.row_version}</dd></div></dl></Card>
      <Card title={loan.submission_snapshot ? 'Frozen submission inputs' : 'Saved draft inputs'}><dl className="key-value-list"><div><dt>Applicant</dt><dd>{loan.applicant_profile.full_name}</dd></div><div><dt>Date of birth</dt><dd>{loan.applicant_profile.date_of_birth || 'Not provided'}</dd></div><div><dt>Employment</dt><dd>{loan.applicant_profile.employment_type ? stateLabel(loan.applicant_profile.employment_type) : 'Not provided'}</dd></div><div><dt>Monthly income</dt><dd>{loans.inr(loan.financial_profile.monthly_income)}</dd></div><div><dt>Existing monthly debt</dt><dd>{loans.inr(loan.financial_profile.existing_monthly_debt)}</dd></div><div><dt>Monthly expenses</dt><dd>{loans.inr(loan.financial_profile.monthly_expenses)}</dd></div><div><dt>Declared credit score</dt><dd>{loan.financial_profile.declared_credit_score ?? 'Not provided'} (unverified)</dd></div><div><dt>Synthetic evidence reference</dt><dd>{loan.synthetic_kyc_reference || 'Not provided'}</dd></div></dl></Card></div>
    <LoanCalculationPanel loanId={loan.id} version={loan.row_version} disabled={busy} />
    {user?.permissions.includes('kyc:manage_own') && <Card title="Synthetic KYC" description="Manage generated evidence and follow its mock verification without changing the loan decision state."><Link className="button button-secondary" to={`/applications/${id}/kyc`}>Manage synthetic documents</Link></Card>}
    <Card title="Application history">{history.isPending ? <Spinner label="Loading history…" /> : history.isError ? <Alert variant="error">{errorMessage(history.error)}</Alert> : <><ol className="loan-timeline">{history.data.items.map(item => <li key={item.id}><div><StateBadge state={item.to_status} /><span className="body-muted">{new Date(item.occurred_at).toLocaleString()}</span></div><p>{stateLabel(item.reason_code)}</p>{item.reason_text && <p>{item.reason_text}</p>}</li>)}</ol><div className="pagination"><Button variant="secondary" disabled={historyPage === 1} onClick={() => setHistoryPage(value => value - 1)}>Previous events</Button><span>Page {historyPage}</span><Button variant="secondary" disabled={historyPage * 20 >= history.data.total} onClick={() => setHistoryPage(value => value + 1)}>Next events</Button></div></>}</Card>
    {['DRAFT', 'SUBMITTED', 'MANUAL_REVIEW'].includes(loan.status) && <Card title="Withdraw application" description="Withdrawal closes this application and preserves its recorded history."><form className="form-stack" onSubmit={event => { event.preventDefault(); void withdraw() }}><Input label="Withdrawal reason" required maxLength={255} value={reason} onChange={event => setReason(event.target.value)} /><div className="form-actions"><Button type="submit" variant="danger" busy={busy}>Withdraw application</Button><Button variant="secondary" disabled={busy} onClick={() => { void query.refetch(); void history.refetch() }}>Reload application</Button></div></form></Card>}
  </div>
}
