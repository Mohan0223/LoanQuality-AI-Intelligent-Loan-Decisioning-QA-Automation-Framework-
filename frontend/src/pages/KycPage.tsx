import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useAuth } from '../auth/AuthProvider'
import { Alert, Badge, Button, Card, EmptyState, Input, PageHeader, Spinner } from '../components/ui'
import { ApiError, errorMessage, saveAttachment } from '../services/api'
import * as kyc from '../services/kyc'

const categories: { value: kyc.DocumentType; label: string }[] = [
  { value: 'SYNTHETIC_IDENTITY', label: 'Synthetic identity' },
  { value: 'ADDRESS_PROOF', label: 'Address proof' },
  { value: 'INCOME_PROOF', label: 'Income proof' },
  { value: 'MOCK_PAN', label: 'Mock PAN-format document' },
  { value: 'EMPLOYMENT_PROOF', label: 'Employment proof' },
]
const categoryLabel = (value: kyc.DocumentType) => categories.find(item => item.value === value)?.label || value
const statusLabel = (value: string) => value.toLowerCase().replaceAll('_', ' ').replace(/^./, initial => initial.toUpperCase())
const dateTime = (value: string | null | undefined) => value ? new Date(value).toLocaleString() : 'Not recorded'
const statusTone = (value: kyc.KycStatus) => value === 'VERIFIED' ? 'success' : ['EXPIRED', 'FAILED', 'SERVICE_UNAVAILABLE', 'MANUAL_REVIEW'].includes(value) ? 'warning' : 'neutral'
const uncertain = (error: unknown) => !(error instanceof ApiError) || error.status === 0 || error.status >= 500

export function KycPage() {
  const { id = '' } = useParams()
  const { user } = useAuth()
  const identity = `${user?.user_id}:${id}`
  const allowed = Boolean(id && user?.permissions.includes('kyc:manage_own'))
  const query = useQuery({ queryKey: ['kyc', user?.user_id, id], queryFn: () => kyc.getCase(id), enabled: false, refetchOnWindowFocus: false, refetchOnReconnect: false })
  const [initialRead, setInitialRead] = useState<{ identity: string; error: unknown } | null>(null)
  const readGeneration = useRef(0)
  const refetch = query.refetch
  const loadInitial = useCallback(async () => {
    const attempt = ++readGeneration.current
    setInitialRead(null)
    try {
      const result = await refetch({ cancelRefetch: false })
      if (attempt === readGeneration.current) setInitialRead({ identity, error: result.isError ? result.error : null })
    } catch (failure) {
      if (attempt === readGeneration.current) setInitialRead({ identity, error: failure })
    }
  }, [identity, refetch])
  useEffect(() => {
    // A cached VERIFIED case may have expired, changed or been withdrawn since
    // its last visit. Read fresh once before mounting the editable workspace.
    if (allowed) void loadInitial()
    return () => { readGeneration.current += 1 }
  }, [allowed, loadInitial])
  if (!user?.permissions.includes('kyc:manage_own')) return <Card><EmptyState title="Access restricted" description="Your account cannot manage synthetic KYC evidence." /></Card>
  if (!initialRead || initialRead.identity !== identity) return <Spinner label="Loading synthetic KYC…" />
  if (initialRead.error || query.isError || !query.data) return <Card><Alert variant="error">{errorMessage(initialRead.error || query.error)}</Alert><Button onClick={() => { void loadInitial() }}>Reload case</Button></Card>
  return <KycWorkspace key={`${user.user_id}:${id}`} initial={query.data} />
}

function VerificationDetails({ verification }: { verification: kyc.Verification }) {
  return <div className="kyc-verification-details">
    <dl className="key-value-list"><div><dt>Recorded status</dt><dd>{statusLabel(verification.status)}</dd></div><div><dt>Completed</dt><dd>{dateTime(verification.completed_at)}</dd></div><div><dt>Provider reference</dt><dd>{verification.provider_reference || 'No provider result'}</dd></div><div><dt>Provider version</dt><dd>{verification.provider_version || 'Not recorded'}</dd></div></dl>
    {verification.reason_codes.length > 0 && <ul className="kyc-reasons" aria-label="Verification reasons">{verification.reason_codes.map(reason => <li key={reason}>{statusLabel(reason)}</li>)}</ul>}
    {verification.attempts.length > 0 && <details className="kyc-attempt-details"><summary>{verification.attempt_count} provider attempt{verification.attempt_count === 1 ? '' : 's'}</summary><ol className="kyc-attempts">{verification.attempts.map(attempt => <li key={attempt.number}><strong>Attempt {attempt.number}</strong><span>{statusLabel(attempt.code)} · {attempt.http_status == null ? 'No HTTP response' : `HTTP ${attempt.http_status}`} · {attempt.duration_ms} ms</span></li>)}</ol></details>}
  </div>
}

function KycWorkspace({ initial }: { initial: kyc.KycCase }) {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const id = initial.application_id
  const [current, setCurrent] = useState(initial)
  const [metadata, setMetadata] = useState<kyc.DocumentMetadata>({ document_type: 'SYNTHETIC_IDENTITY', format: 'pdf', synthetic_identity_reference: initial.default_identity_reference, expires_on: initial.default_expires_on })
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [success, setSuccess] = useState('')
  const [uploadPending, setUploadPending] = useState(false), [verificationPending, setVerificationPending] = useState(false)
  const [needsRefresh, setNeedsRefresh] = useState(false)
  const [documentPage, setDocumentPage] = useState(1), [historyPage, setHistoryPage] = useState(1)
  const fileInput = useRef<HTMLInputElement>(null)
  const generation = useRef(0)
  const uploadAttempt = useRef<{ key: string; version: number; file: File; metadata: kyc.DocumentMetadata } | null>(null)
  const verificationAttempt = useRef<{ key: string; version: number; retry: boolean } | null>(null)
  const documents = useQuery({ queryKey: ['kyc-documents', user?.user_id, id, documentPage], queryFn: () => kyc.getDocuments(id, documentPage) })
  const history = useQuery({ queryKey: ['kyc-history', user?.user_id, id, historyPage], queryFn: () => kyc.getVerifications(id, historyPage) })
  useEffect(() => () => { generation.current += 1 }, [])

  function clearFile() { setFile(null); if (fileInput.current) fileInput.current.value = '' }
  function changeMetadata(field: keyof kyc.DocumentMetadata, value: string) {
    setMetadata(previous => ({ ...previous, [field]: value })); clearFile(); uploadAttempt.current = null; setError(''); setSuccess('')
  }
  async function refreshEvidence() {
    await queryClient.invalidateQueries({ queryKey: ['kyc-documents', user?.user_id, id] })
    await queryClient.invalidateQueries({ queryKey: ['kyc-history', user?.user_id, id] })
  }
  function acceptCase(next: kyc.KycCase) {
    setCurrent(next)
    queryClient.setQueryData(['kyc', user?.user_id, id], next)
  }
  async function refreshCurrent(attempt: number): Promise<boolean> {
    let latest: kyc.KycCase
    try { latest = await kyc.getCase(id) }
    catch (failure) {
      if (attempt === generation.current) setError(`The request was recorded, but current status could not be loaded. ${errorMessage(failure)} Reload the case before starting another operation.`)
      return false
    }
    if (attempt !== generation.current) return false
    acceptCase(latest); setNeedsRefresh(false)
    await refreshEvidence()
    return attempt === generation.current
  }
  async function run(operation: (attempt: number) => Promise<void>) {
    const attempt = ++generation.current
    setBusy(true); setError(''); setSuccess('')
    try { await operation(attempt) }
    catch (failure) { if (attempt === generation.current) setError(errorMessage(failure)) }
    finally { if (attempt === generation.current) setBusy(false) }
  }
  async function reload() {
    await run(async attempt => {
      const latest = await kyc.getCase(id)
      if (attempt !== generation.current) return
      acceptCase(latest); uploadAttempt.current = null; verificationAttempt.current = null
      setUploadPending(false); setVerificationPending(false); setNeedsRefresh(false); clearFile()
      await refreshEvidence()
      if (attempt === generation.current) setSuccess('Case reloaded. Review recorded evidence before starting another request.')
    })
  }
  async function template(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    await run(async attempt => {
      const download = await kyc.downloadTemplate(id, metadata)
      if (attempt === generation.current) { saveAttachment(download); setSuccess('Synthetic template downloaded. Choose that unchanged file below to upload it.') }
    })
  }
  async function upload() {
    if (!file && !uploadAttempt.current) { setError('Choose the generated synthetic document before uploading.'); return }
    if (!uploadAttempt.current && file) uploadAttempt.current = { key: crypto.randomUUID(), version: current.row_version, metadata: { ...metadata }, file }
    const savedAttempt = uploadAttempt.current
    if (!savedAttempt) return
    await run(async attempt => {
      try {
        await kyc.uploadDocument(id, savedAttempt.metadata, savedAttempt.file, savedAttempt.version, savedAttempt.key)
      } catch (failure) {
        if (attempt === generation.current) {
          if (uncertain(failure)) setUploadPending(true)
          else { uploadAttempt.current = null; setUploadPending(false) }
        }
        throw failure
      }
      if (attempt !== generation.current) return
      // A confirmed replay can contain a historical case. Do not adopt its
      // capabilities or turn a subsequent GET failure into an uncertain write.
      uploadAttempt.current = null; setUploadPending(false); setNeedsRefresh(true); clearFile()
      if (await refreshCurrent(attempt)) setSuccess('Synthetic document uploaded.')
    })
  }
  async function verify(retry: boolean) {
    if (!verificationAttempt.current) verificationAttempt.current = { key: crypto.randomUUID(), version: current.row_version, retry }
    const savedAttempt = verificationAttempt.current
    await run(async attempt => {
      try {
        await kyc.verify(id, savedAttempt.version, savedAttempt.key, savedAttempt.retry)
      } catch (failure) {
        if (attempt === generation.current) {
          const recordedUnavailable = failure instanceof ApiError && failure.code === 'kyc_provider_unavailable'
          if (recordedUnavailable) {
            verificationAttempt.current = null; setVerificationPending(false); setNeedsRefresh(true)
            if (await refreshCurrent(attempt)) setError(errorMessage(failure))
            return
          } else if (uncertain(failure)) setVerificationPending(true)
          else { verificationAttempt.current = null; setVerificationPending(false) }
        }
        throw failure
      }
      if (attempt !== generation.current) return
      verificationAttempt.current = null; setVerificationPending(false); setNeedsRefresh(true)
      if (await refreshCurrent(attempt)) setSuccess('Mock verification recorded. This does not make a loan decision.')
    })
  }
  const pending = uploadPending || verificationPending
  const blocked = pending || needsRefresh
  const readOnly = !current.capabilities.can_upload
  const selectedLimit = `${new Intl.NumberFormat('en-IN').format(current.limits.max_file_bytes)} bytes`

  return <div className="page-stack"><PageHeader eyebrow="SYNTHETIC EVIDENCE" title="Synthetic KYC" description="Manage generated demonstration documents and follow their mock verification." action={<Link className="button button-secondary" to={`/applications/${id}`}>Back to application</Link>} />
    <Alert variant="info">Use only the generated synthetic templates. Real identity documents and bank credentials are not accepted. A mock check does not verify a real identity or make a loan decision.</Alert>
    {error && <Alert variant="error">{error}</Alert>}{success && <Alert variant="success">{success}</Alert>}
    {pending && <Alert variant="info">The last response was not confirmed. Retry the same request, or reload the case and review recorded evidence before starting another operation.</Alert>}
    {needsRefresh && <Alert variant="info">The request was recorded. Reload the case to confirm current status before starting another operation.</Alert>}
    <Card title="Verification status"><div className="kyc-status-line"><output aria-label="KYC status"><Badge tone={needsRefresh ? 'warning' : statusTone(current.status)}>{needsRefresh ? 'Refresh required' : statusLabel(current.status)}</Badge></output><p>Application status: <strong>{statusLabel(current.loan_status)}</strong></p><p>Case revision <strong>{current.row_version}</strong> · Evidence version <strong>{current.evidence_version}</strong></p></div>
      {current.status !== current.recorded_status && <p className="body-muted">Last recorded status: {statusLabel(current.recorded_status)}. Current document validity determines the effective status shown above.</p>}
      {current.status === 'SERVICE_UNAVAILABLE' && <Alert variant="info">The provider could not complete the check. A technical failure is not evidence of fraud. Review the attempt history, then request an eligible retry.</Alert>}
      {current.status === 'MANUAL_REVIEW' && <Alert variant="info">The synthetic evidence needs review. This indication does not create an assigned review task or establish fraud.</Alert>}
      <p className="body-muted">Required evidence: {current.required_document_types.map(categoryLabel).join(', ') || 'No document categories configured'}.</p>
      {current.missing_document_types.length > 0 && <p><strong>Missing:</strong> {current.missing_document_types.map(categoryLabel).join(', ')}.</p>}
      <div className="form-actions"><Button busy={busy} disabled={blocked || !current.capabilities.can_verify} onClick={() => { void verify(false) }}>Run mock verification</Button><Button variant="secondary" busy={busy} disabled={blocked || !current.capabilities.can_retry} onClick={() => { void verify(true) }}>Retry verification</Button>{verificationPending && <Button variant="secondary" busy={busy} onClick={() => { void verify(verificationAttempt.current?.retry || false) }}>Retry same verification request</Button>}<Button variant="secondary" disabled={busy} onClick={() => { void reload() }}>Reload case</Button></div>
      {!needsRefresh && current.current_verification && <VerificationDetails verification={current.current_verification} />}
    </Card>
    <Card title="Generate and upload evidence" description="Download a template for these exact details, then choose the unchanged downloaded file.">
      {readOnly && <Alert variant="info">Uploads are closed for this application. Recorded evidence and verification history remain available.</Alert>}
      <form className="form-stack" onSubmit={event => { void template(event) }}><fieldset disabled={busy || blocked || readOnly}><legend className="sr-only">Synthetic document details</legend><div className="field-row"><label className="field"><span>Document category</span><select aria-label="Document category" value={metadata.document_type} onChange={event => changeMetadata('document_type', event.target.value)}>{categories.map(item => <option value={item.value} key={item.value}>{item.label}</option>)}</select></label><label className="field"><span>File format</span><select aria-label="File format" value={metadata.format} onChange={event => changeMetadata('format', event.target.value)}>{current.limits.allowed_formats.map(format => <option value={format} key={format}>{format.toUpperCase()}</option>)}</select></label><Input label="Synthetic identity reference" required maxLength={50} pattern="SYN-ID-[A-Z0-9][A-Z0-9-]*" hint="Use the same SYN-ID reference for the application's evidence. No real government identifiers." value={metadata.synthetic_identity_reference} onChange={event => changeMetadata('synthetic_identity_reference', event.target.value)} /><Input label="Document expires on" type="date" required value={metadata.expires_on} onChange={event => changeMetadata('expires_on', event.target.value)} /></div></fieldset><div className="form-actions"><Button variant="secondary" type="submit" busy={busy} disabled={blocked || readOnly}>Download synthetic template</Button></div></form>
      <div className="kyc-upload form-stack"><div className="field"><label htmlFor="kyc-file">Generated synthetic document</label><input ref={fileInput} id="kyc-file" className="input" type="file" accept="application/pdf,image/png,image/jpeg,.pdf,.png,.jpg,.jpeg" disabled={busy || blocked || readOnly} onChange={event => { setFile(event.target.files?.[0] || null); uploadAttempt.current = null; setError(''); setSuccess('') }} /><p className="field-hint">Maximum {selectedLimit} per file; up to {current.limits.max_documents} recorded documents per application.</p></div>{file && <p className="body-muted">Selected: {file.name}</p>}<div className="form-actions"><Button busy={busy} disabled={verificationPending || needsRefresh || readOnly || (!file && !uploadPending)} onClick={() => { void upload() }}>{uploadPending ? 'Retry upload' : 'Upload document'}</Button></div></div>
    </Card>
    <Card title="Current documents">{current.documents.items.length === 0 ? <EmptyState title="No synthetic evidence uploaded" description="Generate and upload the required document categories to prepare this case." /> : <div className="kyc-document-grid">{current.documents.items.map(document => <section key={document.id} className="kyc-document"><div className="kyc-document-heading"><h3>{categoryLabel(document.document_type)}</h3><Badge tone={document.is_expired ? 'warning' : 'neutral'}>{document.is_expired ? 'Expired' : document.format.toUpperCase()}</Badge></div><dl className="key-value-list"><div><dt>Synthetic reference</dt><dd>{document.synthetic_identity_reference}</dd></div><div><dt>Valid through</dt><dd>{document.expires_on}</dd></div><div><dt>Size</dt><dd>{new Intl.NumberFormat('en-IN').format(document.size_bytes)} bytes</dd></div></dl><Button variant="secondary" disabled={busy || document.is_expired || !document.content_available} onClick={() => { void run(async attempt => { const download = await kyc.downloadDocument(id, document.id); if (attempt === generation.current) saveAttachment(download) }) }}>Download {categoryLabel(document.document_type).toLowerCase()}</Button>{!document.content_available && <p className="body-muted">Download unavailable; metadata retained.</p>}</section>)}</div>}</Card>
    <Card title="Document history">{documents.isPending ? <Spinner label="Loading document history…" /> : documents.isError ? <Alert variant="error">{errorMessage(documents.error)}</Alert> : <><div className="table-wrap"><table className="data-table"><caption className="sr-only">Recorded synthetic document history</caption><thead><tr><th>Category</th><th>Recorded</th><th>Expires</th><th>Evidence</th></tr></thead><tbody>{documents.data.items.map(document => <tr key={document.id}><td>{categoryLabel(document.document_type)}</td><td>{dateTime(document.created_at)}</td><td>{document.expires_on}</td><td>{document.is_current ? 'Current' : 'Replaced'}{document.is_expired ? ' · Expired' : ''}{!document.content_available ? ' · Download unavailable' : ''}</td></tr>)}</tbody></table></div><div className="pagination"><Button variant="secondary" disabled={documentPage === 1 || documents.isFetching} onClick={() => setDocumentPage(value => value - 1)}>Previous documents</Button><span>Page {documentPage}</span><Button variant="secondary" disabled={documentPage * 20 >= documents.data.total || documents.isFetching} onClick={() => setDocumentPage(value => value + 1)}>Next documents</Button></div></>}</Card>
    <Card title="Verification history">{history.isPending ? <Spinner label="Loading verification history…" /> : history.isError ? <Alert variant="error">{errorMessage(history.error)}</Alert> : history.data.items.length === 0 ? <EmptyState title="No verification recorded" description="Request a mock check when the evidence is ready. Provider outcomes are controlled by the service." /> : <><ol className="kyc-history">{history.data.items.map(verification => <li key={verification.id}><h3>{statusLabel(verification.status)}</h3><VerificationDetails verification={verification} /></li>)}</ol><div className="pagination"><Button variant="secondary" disabled={historyPage === 1 || history.isFetching} onClick={() => setHistoryPage(value => value - 1)}>Previous verifications</Button><span>Page {historyPage}</span><Button variant="secondary" disabled={historyPage * 20 >= history.data.total || history.isFetching} onClick={() => setHistoryPage(value => value + 1)}>Next verifications</Button></div></>}</Card>
  </div>
}
