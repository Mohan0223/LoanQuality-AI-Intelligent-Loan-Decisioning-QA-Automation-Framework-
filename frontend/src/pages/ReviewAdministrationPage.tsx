import { useCallback, useEffect, useRef, useState } from 'react'
import { useAuth } from '../auth/AuthProvider'
import { Alert, Button, Card, EmptyState, Input, PageHeader, Spinner } from '../components/ui'
import { ApiError, errorMessage } from '../services/api'
import type { Page } from '../services/loans'
import * as reviews from '../services/reviews'

export function ReviewAdministrationPage() {
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState('')
  const [data, setData] = useState<{ page: number; cases: Page<reviews.AdministrativeCase> } | null>(null)
  const [error, setError] = useState('')
  const generation = useRef(0)
  const load = useCallback(async () => {
    const attempt = ++generation.current
    setData(null); setError('')
    try { const cases = await reviews.listAdministrativeCases(page); if (attempt === generation.current) setData({ page, cases }) }
    catch (failure) { if (attempt === generation.current) setError(errorMessage(failure)) }
  }, [page])
  useEffect(() => { void load(); window.addEventListener('focus', load); return () => { generation.current += 1; window.removeEventListener('focus', load) } }, [load])
  const current = data?.page === page ? data.cases : null
  return <div className="page-stack"><PageHeader eyebrow="REVIEW CONFIGURATION" title="Review assignments" description="Assign eligible staff and control narrowly scoped final-decision authority." action={<Button variant="secondary" onClick={() => { void load() }}>Reload open cases</Button>} />
    <Alert variant="info">This configuration view excludes applicant financial facts and private notes. Administrator status alone does not authorize an underwriting decision.</Alert>
    <Card title="Open manual-review cases">{error ? <Alert variant="error">{error}</Alert> : !current ? <Spinner label="Loading open review cases…" /> : <>{current.items.length ? <ul className="loan-timeline" aria-label="Configurable review cases">{current.items.map(item => <li key={item.application_id}><strong>{item.application_number}</strong><p>Assigned reviewer: {item.reviewer_name || 'Unassigned'}</p><Button variant="secondary" onClick={() => setSelected(item.application_id)}>Configure {item.application_number}</Button></li>)}</ul> : <EmptyState title="No open review cases" description="Only applications with a recorded manual-review decision appear here." />}<div className="pagination"><Button variant="secondary" disabled={page === 1} onClick={() => setPage(value => value - 1)}>Previous cases</Button><span>Page {page}</span><Button variant="secondary" disabled={page * current.page_size >= current.total} onClick={() => setPage(value => value + 1)}>Next cases</Button></div></>}</Card>
    {selected && <AssignmentEditor key={selected} id={selected} onChanged={load} />}
  </div>
}

function AssignmentEditor({ id, onChanged }: { id: string; onChanged: () => Promise<void> }) {
  const { user } = useAuth()
  const [page, setPage] = useState(1)
  const [snapshot, setSnapshot] = useState<{ item: reviews.AdministrativeCase; reviewers: Page<reviews.EligibleReviewer>; page: number } | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [selected, setSelected] = useState('')
  const [hours, setHours] = useState('1')
  const [assignmentConfirmed, setAssignmentConfirmed] = useState(false)
  const [grantConfirmed, setGrantConfirmed] = useState(false)
  const [revokeConfirmed, setRevokeConfirmed] = useState(false)
  const [busy, setBusy] = useState(false)
  const writing = useRef(false)
  const generation = useRef(0)
  const load = useCallback(async (pageNumber: number) => {
    const attempt = ++generation.current
    setSnapshot(null); setError(''); setAssignmentConfirmed(false); setGrantConfirmed(false); setRevokeConfirmed(false)
    try {
      const [cases, reviewers] = await Promise.all([reviews.listAdministrativeCases(1, id), reviews.listEligibleReviewers(id, pageNumber)])
      const item = cases.items.find(row => row.application_id === id)
      if (!item) throw new ApiError('not_found', 404)
      if (attempt === generation.current) { setSnapshot({ item, reviewers, page: pageNumber }); setSelected(reviewers.items.some(row => row.id === item.reviewer_id) ? item.reviewer_id! : '') }
    } catch (failure) { if (attempt === generation.current) setError(errorMessage(failure)) }
  }, [id])
  useEffect(() => {
    void load(page)
    const focus = () => { if (!writing.current) void load(page) }
    window.addEventListener('focus', focus)
    return () => { generation.current += 1; window.removeEventListener('focus', focus) }
  }, [load, page])
  const data = snapshot?.page === page ? snapshot : null
  async function perform(action: 'assign' | 'grant' | 'revoke') {
    if (!data || writing.current) return
    if ((action === 'assign' && (!assignmentConfirmed || !selected || selected === data.item.reviewer_id)) || (action === 'grant' && !grantConfirmed) || (action === 'revoke' && !revokeConfirmed)) return
    writing.current = true; setBusy(true); setNotice('')
    try {
      if (action === 'assign') await reviews.assignReviewer(data.item, selected)
      if (action === 'grant') await reviews.grantOverride(data.item, Number(hours))
      if (action === 'revoke') await reviews.revokeOverride(data.item)
      setNotice(action === 'assign' ? 'Reviewer assignment recorded. Replacement revokes previous override grants.' : action === 'grant' ? 'Scoped override grant recorded. Current recipient eligibility is enforced by the server.' : 'Selected grant revocation recorded. Review the current authority below.')
      await load(page); await onChanged()
    } catch (failure) {
      generation.current += 1; setSnapshot(null)
      setError(`${errorMessage(failure)} Reload configuration before another write; uncertain requests are not resent automatically.`)
    } finally { writing.current = false; setBusy(false) }
  }
  return <Card title="Configure selected review"><div className="page-stack"><Button variant="secondary" disabled={busy} onClick={() => { void load(page) }}>Reload configuration</Button>{notice && <Alert variant="success">{notice}</Alert>}{error ? <Alert variant="error">{error}</Alert> : !data ? <Spinner label="Loading current review configuration…" /> : <>
    <dl className="key-value-list"><div><dt>Application</dt><dd>{data.item.application_number}</dd></div><div><dt>Current reviewer</dt><dd>{data.item.reviewer_name || 'Unassigned'}</dd></div><div><dt>Current authority</dt><dd>{data.item.grant_expires_at ? `Expires ${new Date(data.item.grant_expires_at).toLocaleString()}` : 'No active override grant'}</dd></div></dl>
    <form className="form-stack" onSubmit={event => { event.preventDefault(); void perform('assign') }}><label className="field">Eligible reviewer<select aria-label="Eligible reviewer" className="input" required disabled={busy} value={selected} onChange={event => { setSelected(event.target.value); setAssignmentConfirmed(false); setGrantConfirmed(false) }}><option value="">Choose an eligible reviewer</option>{data.reviewers.items.map(row => <option key={row.id} value={row.id}>{row.full_name} · {row.email}</option>)}</select></label>{!data.reviewers.items.length && <p>No eligible staff on this page. Applicant-only accounts, inactive/unverified staff and your own account are excluded.</p>}<div className="pagination"><Button variant="secondary" disabled={busy || page === 1} onClick={() => setPage(value => value - 1)}>Previous staff</Button><span>Staff page {page}</span><Button variant="secondary" disabled={busy || page * data.reviewers.page_size >= data.reviewers.total} onClick={() => setPage(value => value + 1)}>Next staff</Button></div><label className="checkbox-field"><input type="checkbox" checked={assignmentConfirmed} disabled={busy} onChange={event => setAssignmentConfirmed(event.target.checked)} /><span>I confirm this assignment or replacement and revocation of prior override grants.</span></label><Button type="submit" disabled={!selected || !assignmentConfirmed || selected === data.item.reviewer_id} busy={busy}>{data.item.reviewer_id ? 'Replace reviewer' : 'Assign reviewer'}</Button></form>
    <form className="form-stack" onSubmit={event => { event.preventDefault(); void perform('grant') }}><h3>Scoped final-decision authority</h3><p>Recipient: {data.item.reviewer_name || 'Assign a reviewer first'}. A grant is separate from assignment and is limited to this application.</p><Input label="Grant duration (hours)" type="number" min={1} max={24} step={1} required value={hours} disabled={busy} onChange={event => { setHours(event.target.value); setGrantConfirmed(false) }} /><label className="checkbox-field"><input type="checkbox" checked={grantConfirmed} disabled={busy} onChange={event => setGrantConfirmed(event.target.checked)} /><span>I confirm scoped final-decision authority for the current assigned reviewer.</span></label><Button type="submit" busy={busy} disabled={!grantConfirmed || !data.item.reviewer_id || data.item.reviewer_id === user?.user_id || (selected !== '' && selected !== data.item.reviewer_id)}>Grant override authority</Button><p className="body-muted">Reissue revokes the previous grant. The server rechecks eligibility and current authority. You cannot grant authority to yourself.</p></form>
    {data.item.grant_id && <form className="form-stack" onSubmit={event => { event.preventDefault(); void perform('revoke') }}><label className="checkbox-field"><input type="checkbox" checked={revokeConfirmed} disabled={busy} onChange={event => setRevokeConfirmed(event.target.checked)} /><span>I confirm revocation of the displayed override grant.</span></label><Button type="submit" variant="danger" busy={busy} disabled={!revokeConfirmed}>Revoke displayed grant</Button></form>}
  </>}</div></Card>
}
