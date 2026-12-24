import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router'
import { useAuth } from '../auth/AuthProvider'
import { Alert, Badge, Button, Card, EmptyState, Input, PageHeader, Spinner } from '../components/ui'
import { ApiError, errorMessage } from '../services/api'
import * as reviews from '../services/reviews'
import { inr, dtiPercent, type Page } from '../services/loans'

const label = (value: string) => value.replaceAll('_', ' ').toLowerCase().replace(/^./, letter => letter.toUpperCase())
const dateTime = (value: string) => new Date(value).toLocaleString()
function Status({ value }: { value: string }) { return <Badge tone={value === 'APPROVED' ? 'success' : 'warning'}>{label(value)}</Badge> }

export function ReviewsPage() {
  const [status, setStatus] = useState<reviews.ReviewStatus>('MANUAL_REVIEW')
  const [page, setPage] = useState(1)
  const identity = `${status}:${page}`
  const [result, setResult] = useState<{ identity: string; data: Page<reviews.ReviewSummary> } | null>(null)
  const [error, setError] = useState('')
  const generation = useRef(0)
  const load = useCallback(async () => {
    const attempt = ++generation.current
    setResult(null); setError('')
    try {
      const data = await reviews.listReviews(page, status)
      if (attempt === generation.current) setResult({ identity, data })
    } catch (failure) { if (attempt === generation.current) setError(errorMessage(failure)) }
  }, [identity, page, status])
  useEffect(() => {
    void load()
    const focus = () => { void load() }
    window.addEventListener('focus', focus)
    return () => { generation.current += 1; window.removeEventListener('focus', focus) }
  }, [load])
  const data = result?.identity === identity ? result.data : null
  return <div className="page-stack"><PageHeader eyebrow="ASSIGNED WORK" title="Assigned reviews" description="Review only the synthetic applications currently assigned to you." action={<Button variant="secondary" onClick={() => { void load() }}>Reload queue</Button>} />
    <Card title="Review queue"><div className="form-stack"><label className="field">Review status<select aria-label="Review status" className="input" value={status} onChange={event => { setStatus(event.target.value as reviews.ReviewStatus); setPage(1) }}>{(['MANUAL_REVIEW', 'APPROVED', 'REJECTED', 'WITHDRAWN'] as const).map(value => <option key={value} value={value}>{label(value)}</option>)}</select></label>
      {error ? <Alert variant="error">{error}</Alert> : !data ? <Spinner label="Loading assigned reviews…" /> : <>{data.items.length === 0 ? <EmptyState title="No assigned reviews" description="No applications match this status and your current assignment." /> : <ul className="loan-timeline" aria-label="Assigned applications">{data.items.map(item => <li key={item.application_id}><Link className="inline-link" to={`/reviews/${item.application_id}`}>{item.application_number}</Link><p><Status value={item.status} /></p></li>)}</ul>}<div className="pagination"><Button variant="secondary" disabled={page === 1} onClick={() => setPage(value => value - 1)}>Previous reviews</Button><span>Page {page}</span><Button variant="secondary" disabled={page * data.page_size >= data.total} onClick={() => setPage(value => value + 1)}>Next reviews</Button></div></>}
    </div></Card></div>
}

export function ReviewDetailPage() {
  const { id = '' } = useParams()
  const { user } = useAuth()
  return <ReviewCase key={`${user?.user_id}:${id}`} id={id} />
}

function ReviewCase({ id }: { id: string }) {
  const { user } = useAuth()
  const [eventPage, setEventPage] = useState(1)
  const [snapshot, setSnapshot] = useState<{ detail: reviews.ReviewDetail; history: Page<reviews.ReviewEvent> & { row_version: number }; evidence: { items: reviews.EvidenceRequest[]; row_version: number }; page: number } | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const writing = useRef(false)
  const generation = useRef(0)
  const [kind, setKind] = useState<reviews.EventKind>('COMMENT')
  const [text, setText] = useState('')
  const [documentType, setDocumentType] = useState('INCOME_PROOF')
  const [recommendation, setRecommendation] = useState<'APPROVED' | 'REJECTED'>('REJECTED')
  const [outcome, setOutcome] = useState<'' | 'APPROVED' | 'REJECTED'>('')
  const [reason, setReason] = useState('')
  const [confirmed, setConfirmed] = useState(false)
  const [now, setNow] = useState(Date.now())
  const load = useCallback(async (pageNumber: number) => {
    const attempt = ++generation.current
    setSnapshot(null); setError(''); setConfirmed(false)
    try {
      const [detail, history, evidence] = await Promise.all([reviews.getReview(id), reviews.getEvents(id, pageNumber), reviews.getEvidenceRequests(id)])
      if (detail.application.row_version !== history.row_version) throw new ApiError('review_state_conflict', 409)
      if (detail.application.row_version !== evidence.row_version) throw new ApiError('review_state_conflict', 409)
      if (attempt === generation.current) setSnapshot({ detail, history, evidence, page: pageNumber })
    } catch (failure) { if (attempt === generation.current) setError(errorMessage(failure)) }
  }, [id])
  useEffect(() => {
    void load(eventPage)
    const focus = () => { if (!writing.current) void load(eventPage) }
    window.addEventListener('focus', focus)
    return () => { generation.current += 1; window.removeEventListener('focus', focus) }
  }, [eventPage, load])
  useEffect(() => { const timer = window.setInterval(() => setNow(Date.now()), 1000); return () => window.clearInterval(timer) }, [])
  const data = snapshot?.page === eventPage ? snapshot : null
  async function submit(event: FormEvent, final: boolean) {
    event.preventDefault()
    if (!data || writing.current) return
    if (final && (!confirmed || !outcome || !data.detail.decision || !data.detail.policy_id)) return
    writing.current = true; setBusy(true); setError(''); setNotice('')
    try {
      if (final && outcome && data.detail.decision && data.detail.policy_id) {
        await reviews.resolveReview(id, data.detail.application.row_version, { prior_decision_id: data.detail.decision.id, policy_id: data.detail.policy_id, outcome, internal_reason: reason })
        setReason(''); setConfirmed(false); setNotice('Final decision recorded. The applicant can read its public outcome.')
      } else {
        const body: reviews.EventInput = { kind, internal_text: text }
        if (kind === 'EVIDENCE_REQUEST') body.requested_document_type = documentType
        if (kind === 'RECOMMENDATION') body.recommended_outcome = recommendation
        await reviews.recordEvent(id, data.detail.application.row_version, body)
        setText(''); setNotice('Private review event recorded. The application outcome is unchanged.')
      }
      setEventPage(1)
      await load(1)
    } catch (failure) {
      generation.current += 1; setSnapshot(null)
      setError(`${errorMessage(failure)} Reload the review and check its history before another write.`)
    } finally { writing.current = false; setBusy(false) }
  }
  const open = data?.detail.application.status === 'MANUAL_REVIEW'
  const grant = data?.detail.override_grant
  const canResolve = Boolean(grant && Date.parse(grant.expires_at) > now)
  const canRecord = user?.permissions.includes(kind === 'RECOMMENDATION' ? 'review:recommend_assigned' : 'review:comment_assigned')
  async function acceptEvidence(item: reviews.EvidenceRequest) {
    if (!data || !item.submission_id || !item.verification_id || writing.current) return
    writing.current = true; setBusy(true); setError(''); setNotice('')
    try {
      await reviews.acceptEvidence(id, item.id, data.detail.application.row_version, { submission_id: item.submission_id, verification_id: item.verification_id, internal_reason: 'Verified supplemental evidence accepted for review.' })
      setNotice('Supplemental evidence accepted.'); await load(eventPage)
    } catch (failure) { setError(`${errorMessage(failure)} Reload the review before retrying.`) } finally { writing.current = false; setBusy(false) }
  }
  return <div className="page-stack"><PageHeader eyebrow="PRIVATE STAFF REVIEW" title="Review details" description={data?.detail.application.application_number} action={<Button variant="secondary" disabled={busy} onClick={() => { setConfirmed(false); void load(eventPage) }}>Reload review</Button>} />
    <Link className="inline-link" to="/reviews">Back to assigned reviews</Link>
    {notice && <Alert variant="success">{notice}</Alert>}
    {error ? <Alert variant="error">{error}</Alert> : !data ? <Spinner label="Loading current review…" /> : <>
      <Card title="Original synthetic assessment"><p><Status value={data.detail.application.status} /></p><dl className="key-value-list"><div><dt>Application</dt><dd>{data.detail.application.application_number}</dd></div><div><dt>Current revision</dt><dd>{data.detail.application.row_version}</dd></div><div><dt>Original outcome</dt><dd>{data.detail.decision ? label(data.detail.decision.outcome) : 'Not recorded'}</dd></div><div><dt>Policy version</dt><dd>{data.detail.decision?.policy_version ?? 'Not recorded'}</dd></div><div><dt>Mock credit score</dt><dd>{data.detail.decision?.assessed_values?.mock_credit_score ?? 'Not available'}</dd></div><div><dt>Mock monthly income</dt><dd>{inr(data.detail.decision?.assessed_values?.mock_monthly_income ?? null)}</dd></div><div><dt>Frozen declared monthly debt</dt><dd>{inr(data.detail.decision?.assessed_values?.declared_existing_debt ?? null)}</dd></div><div><dt>Monthly payment</dt><dd>{inr(data.detail.decision?.assessed_values?.monthly_payment ?? null)}</dd></div><div><dt>Assessed projected DTI</dt><dd>{dtiPercent(data.detail.decision?.assessed_values?.projected_dti_exact ?? null)}</dd></div><div><dt>KYC used by assessment</dt><dd>{label(data.detail.decision?.assessed_values?.kyc_status ?? 'UNKNOWN')}</dd></div></dl><ul>{data.detail.decision?.reason_codes.map(value => <li key={value}>{label(value)}</li>)}</ul><p>{data.detail.decision?.disclaimer}</p></Card>
      {data.detail.resolution && <Card title="Recorded final decision"><output aria-label="Staff final outcome"><Status value={data.detail.resolution.outcome} /></output><p>{dateTime(data.detail.resolution.resolved_at)}</p><p className="review-private-text">{data.detail.resolution.internal_reason}</p><p className="body-muted">This internal reason is visible only to authorized assigned staff.</p></Card>}
      <Card title="Supplemental evidence"><p className="body-muted">Evidence remains synthetic and is accepted only after the local exact-match verification succeeds.</p>{data.evidence.items.length === 0 ? <p>No evidence requests recorded.</p> : <ul className="loan-timeline">{data.evidence.items.map(item => <li key={item.id}><strong>{label(item.document_type)}</strong><p>{label(item.status)} · {item.verification_status ? label(item.verification_status) : 'Not verified'}</p>{item.verification_status === 'VERIFIED' && item.submission_id && item.verification_id && open && <Button busy={busy} disabled={busy || !canRecord} onClick={() => { void acceptEvidence(item) }}>Accept verified evidence</Button>}</li>)}</ul>}</Card>
      {open ? <><Card title="Add private review event"><Alert variant="info">Comments and recommendations stay private. Evidence requests are internal records; applicant delivery and fulfillment are not available here.</Alert><form className="form-stack" onSubmit={event => { void submit(event, false) }}><label className="field">Event type<select aria-label="Event type" className="input" value={kind} disabled={busy} onChange={event => setKind(event.target.value as reviews.EventKind)}><option value="COMMENT">Comment</option><option value="EVIDENCE_REQUEST">Internal evidence request</option><option value="RECOMMENDATION">Recommendation</option></select></label><Input autoComplete="off" spellCheck={false} label="Internal note" value={text} required minLength={kind === 'COMMENT' ? 1 : 10} maxLength={2000} disabled={busy} onChange={event => setText(event.target.value)} hint="Use synthetic information only. This text is not shown to applicants." />{kind === 'EVIDENCE_REQUEST' && <label className="field">Requested synthetic document<select aria-label="Requested synthetic document" className="input" value={documentType} disabled={busy} onChange={event => setDocumentType(event.target.value)}>{['SYNTHETIC_IDENTITY', 'MOCK_PAN', 'ADDRESS_PROOF', 'INCOME_PROOF', 'EMPLOYMENT_PROOF'].map(value => <option key={value} value={value}>{label(value)}</option>)}</select></label>}{kind === 'RECOMMENDATION' && <label className="field">Recommended outcome<select aria-label="Recommended outcome" className="input" value={recommendation} disabled={busy} onChange={event => setRecommendation(event.target.value as 'APPROVED' | 'REJECTED')}><option value="APPROVED">Approve</option><option value="REJECTED">Reject</option></select></label>}<Button type="submit" busy={busy} disabled={!canRecord}>Record private event</Button></form></Card>
      <Card title="Final manual decision">{!canResolve ? <Alert variant="info">Final resolution requires a current scoped override grant. Reload after an authorized administrator grants access.</Alert> : <><p>Override authority expires {dateTime(grant!.expires_at)}. The server rechecks current authority and synthetic KYC when you submit.</p><form className="form-stack" onSubmit={event => { void submit(event, true) }}><label className="field">Final outcome<select aria-label="Final outcome" className="input" required value={outcome} disabled={busy} onChange={event => { setOutcome(event.target.value as typeof outcome); setConfirmed(false) }}><option value="">Choose a final outcome</option><option value="APPROVED">Approve</option><option value="REJECTED">Reject</option></select></label><Input autoComplete="off" spellCheck={false} label="Internal resolution reason" required minLength={10} maxLength={1000} value={reason} disabled={busy} onChange={event => { setReason(event.target.value); setConfirmed(false) }} hint="A mandatory private reason. Applicants receive a public reason code." /><label className="checkbox-field"><input type="checkbox" required checked={confirmed} disabled={busy} onChange={event => setConfirmed(event.target.checked)} /><span>I confirm this synthetic final decision and its reason.</span></label><Button type="submit" busy={busy} disabled={!confirmed || !outcome || !canResolve}>Record final decision</Button></form></>}</Card></> : <Alert variant="info">This review is closed. Its recorded evidence is retained.</Alert>}
      <Card title="Private review history">{data.history.items.length ? <ol className="loan-timeline" aria-label="Private review events">{data.history.items.map(item => <li key={item.id}><strong>{label(item.kind)}</strong><p>{dateTime(item.created_at)}</p><p className="review-private-text">{item.internal_text}</p>{item.recommended_outcome && <p>Recommendation: {label(item.recommended_outcome)} (nonbinding)</p>}{item.requested_document_type && <p>Requested document: {label(item.requested_document_type)} (internal only)</p>}</li>)}</ol> : <p>No private events recorded.</p>}<div className="pagination"><Button variant="secondary" disabled={busy || eventPage === 1} onClick={() => setEventPage(value => value - 1)}>Previous private events</Button><span>Page {eventPage}</span><Button variant="secondary" disabled={busy || eventPage * data.history.page_size >= data.history.total} onClick={() => setEventPage(value => value + 1)}>Next private events</Button></div></Card>
    </>}
  </div>
}
