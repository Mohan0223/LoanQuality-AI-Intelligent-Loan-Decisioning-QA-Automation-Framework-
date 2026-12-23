import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Activity, Database, FileText, KeyRound, MailCheck, RefreshCw, ShieldCheck, UserRound } from 'lucide-react'
import { useAuth } from '../auth/AuthProvider'
import { Alert, Badge, Button, Card, EmptyState, Input, PageHeader, PasswordField } from '../components/ui'
import { ApiError, errorMessage, getReadiness, getVersion } from '../services/api'
import * as auth from '../services/auth'
import { inr, listLoans } from '../services/loans'

export const roleLabel = (role: string) => ({ APPLICANT: 'Applicant', ADMINISTRATOR: 'Administrator', LOAN_OFFICER: 'Loan officer', RISK_ANALYST: 'Risk analyst', QA_ENGINEER: 'QA engineer' }[role] || role)

function RecentApplications() {
  const { user } = useAuth()
  const allowed = Boolean(user?.roles.includes('APPLICANT') && user.permissions.includes('loan:read_own'))
  const query = useQuery({ queryKey: ['loans', user?.user_id, 'overview'], queryFn: () => listLoans(1, 3), enabled: allowed })
  if (!allowed) return <EmptyState title="Applicant workspace" description="Your assigned role does not include personal loan applications." />
  if (query.isPending) return <p role="status">Loading applications…</p>
  if (query.isError) return <Alert variant="error">{errorMessage(query.error)}</Alert>
  if (!query.data.items.length) return <EmptyState title="No applications yet" description="Create a synthetic draft and save your progress."><Link to="/applications/new" className="button button-primary">Start application</Link></EmptyState>
  return <div className="page-stack">{query.data.items.map(loan => <div key={loan.id}><Link className="loan-reference" to={`/applications/${loan.id}`}>{loan.application_number}</Link><p className="body-muted">{loan.loan_product?.name || 'Product not selected'} · {inr(loan.requested_amount)} · {loan.status.toLowerCase()}</p></div>)}<Link className="inline-link" to="/applications">View all applications</Link></div>
}

export function OverviewPage() {
  const { user } = useAuth()
  if (!user) return null
  return <div className="page-stack">
    <PageHeader eyebrow="YOUR WORKSPACE" title="Overview" description={`Welcome, ${user.full_name}. Your account is ready for the next step.`} action={<Link className="button button-primary" to="/profile">{user.permissions.includes('profile:manage_own') ? 'Edit profile' : 'View profile'}</Link>} />
    <div className="three-column account-summary">
      <Card><div className="summary-icon"><UserRound aria-hidden="true" /></div><p className="body-muted">Account</p><strong>{user.full_name}</strong><p className="body-muted">{user.email}</p></Card>
      <Card><div className="summary-icon"><MailCheck aria-hidden="true" /></div><p className="body-muted">Email verification</p><strong>Verified</strong><p className="body-muted">Your email is confirmed.</p></Card>
      <Card><div className="summary-icon"><ShieldCheck aria-hidden="true" /></div><p className="body-muted">Account access</p><strong>{user.roles.map(roleLabel).join(', ')}</strong><p className="body-muted">Permissions follow your assigned role.</p></Card>
    </div>
    <div className="two-column">
      <Card title="Your applications" description="A clear view of your loan journey.">
        <RecentApplications />
      </Card>
      <Card title="A good place to start" description="Keep your account ready and protected.">
        <ol className="journey-list">
          <li className="journey-step"><span className="step-number"><MailCheck size={19} aria-hidden="true" /></span><div><strong>Verify your email</strong><p>Your email address has been confirmed.</p></div><Badge tone="success">Done</Badge></li>
          <li className="journey-step"><span className="step-number"><UserRound size={19} aria-hidden="true" /></span><div><Link to="/profile">Review your profile</Link><p>Keep your name and account details current.</p></div></li>
          <li className="journey-step"><span className="step-number"><KeyRound size={19} aria-hidden="true" /></span><div><Link to="/security">Check account security</Link><p>Manage your password and sign-in access.</p></div></li>
        </ol>
      </Card>
    </div>
    <div className="account-note"><ShieldCheck size={19} aria-hidden="true" /><p>This is an educational demonstration. Use synthetic information only.</p></div>
  </div>
}

export function ProfilePage() {
  const { user, updateUser } = useAuth()
  const [fullName, setFullName] = useState(user?.full_name || '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  if (!user) return null
  const currentUser = user
  const canEdit = user.permissions.includes('profile:manage_own')
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(''); setSuccess(''); setBusy(true)
    if (!canEdit) { setBusy(false); return }
    try {
      const account = await auth.updateProfile(currentUser.user_id, fullName)
      updateUser({ ...currentUser, full_name: account.full_name, email: account.email, roles: account.roles })
      setFullName(account.full_name)
      setSuccess('Your profile was updated.')
    } catch (failure) { setError(errorMessage(failure)) }
    finally { setBusy(false) }
  }
  return <div className="page-stack">
    <PageHeader eyebrow="ACCOUNT SETTINGS" title="Profile" description="Your personal account details, in one place." />
    <div className="two-column profile-grid">
      <Card title="Personal details" description="Update the name shown on your account.">
        {error && <Alert variant="error">{error}</Alert>}{success && <Alert variant="success">{success}</Alert>}
        {!canEdit && <Alert variant="info">Your account can view these details. Profile editing is not included in your assigned permissions.</Alert>}
        <form className="form-stack" onSubmit={event => { void submit(event) }}>
          <Input label="Full name" autoComplete="name" required minLength={1} maxLength={160} readOnly={!canEdit} value={fullName} onChange={event => setFullName(event.target.value)} />
          <Input label="Email address" type="email" value={user.email} readOnly hint="Your verified email address cannot be edited here." />
          {canEdit && <div className="form-actions"><Button type="submit" busy={busy}>{busy ? 'Saving…' : 'Save changes'}</Button></div>}
        </form>
      </Card>
      <Card title="Account details">
        <dl className="key-value-list"><div><dt>Email status</dt><dd><Badge tone="success">Verified</Badge></dd></div><div><dt>Assigned roles</dt><dd className="role-list">{user.roles.map(role => <Badge key={role}>{roleLabel(role)}</Badge>)}</dd></div><div><dt>Account reference</dt><dd className="reference-value">{user.user_id}</dd></div></dl>
        <p className="body-muted">Role assignments are managed by an administrator.</p>
        <Link className="inline-link" to="/security">Manage your password</Link>
      </Card>
    </div>
  </div>
}

export function SecurityPage() {
  const { reload } = useAuth()
  const navigate = useNavigate()
  const [current, setCurrent] = useState('')
  const [password, setPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [confirmationError, setConfirmationError] = useState('')
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(''); setConfirmationError('')
    if (password !== confirmation) { setConfirmationError('Passwords must match.'); return }
    setBusy(true)
    try {
      await auth.changePassword(current, password, confirmation)
      setCurrent(''); setPassword(''); setConfirmation('')
      await reload()
      navigate('/sign-in', { replace: true, state: { message: 'Password changed. Sign in again with your new password.' } })
    } catch (failure) { setError(failure instanceof ApiError && failure.code === 'invalid_credentials' ? 'Your current password is incorrect.' : errorMessage(failure)) }
    finally { setBusy(false) }
  }
  return <div className="page-stack">
    <PageHeader eyebrow="ACCOUNT SETTINGS" title="Security" description="Keep your account access under your control." />
    <div className="two-column">
      <Card title="Change password" description="Confirm your current password before choosing a new one.">
        {error && <Alert variant="error">{error}</Alert>}
        <form className="form-stack" onSubmit={event => { void submit(event) }}>
          <PasswordField label="Current password" autoComplete="current-password" required minLength={12} maxLength={128} value={current} onChange={event => setCurrent(event.target.value)} />
          <PasswordField label="New password" autoComplete="new-password" required minLength={12} maxLength={128} hint="Use 12–128 characters. Choose a password unique to this account." value={password} onChange={event => setPassword(event.target.value)} />
          <PasswordField label="Confirm new password" autoComplete="new-password" required minLength={12} maxLength={128} error={confirmationError} value={confirmation} onChange={event => { setConfirmation(event.target.value); setConfirmationError('') }} />
          <div className="form-actions"><Button type="submit" busy={busy}>{busy ? 'Changing password…' : 'Change password'}</Button></div>
        </form>
      </Card>
      <Card title="What happens next?">
        <div className="page-stack"><div className="summary-icon"><ShieldCheck aria-hidden="true" /></div><p>Changing your password signs you out on all devices. You’ll sign in again with your new password.</p><p className="body-muted">Sign out when you finish on a shared device. If you forget your password, use the account recovery flow.</p><Link to="/forgot-password" className="inline-link">Password recovery</Link></div>
      </Card>
    </div>
  </div>
}

export function SystemStatusPage() {
  const readiness = useQuery({ queryKey: ['readiness'], queryFn: getReadiness })
  const version = useQuery({ queryKey: ['version'], queryFn: getVersion })
  const ready = readiness.isSuccess && readiness.data.database === 'connected'
  const pending = readiness.isFetching || version.isFetching
  return <div className="page-stack">
    <PageHeader eyebrow="LIVE ENVIRONMENT" title="System status" description="Current availability, checked against the running services." action={<Button variant="secondary" busy={pending} onClick={() => { void readiness.refetch(); void version.refetch() }}><RefreshCw size={17} aria-hidden="true" />Check connection</Button>} />
    <Card title="Service availability" description="Connection status comes from live responses.">
      <p><span className={`connection-badge ${ready ? 'connected' : 'waiting'}`} role="status">{readiness.isPending ? 'Checking connection' : ready ? 'Connected' : 'Needs attention'}</span></p>
      <dl className="key-value-list service-list"><div><dt><Activity size={19} aria-hidden="true" />API service</dt><dd>{version.isPending ? 'Checking…' : version.isSuccess ? 'Available' : 'Unavailable'}</dd></div><div><dt><Database size={19} aria-hidden="true" />PostgreSQL</dt><dd>{readiness.isPending ? 'Checking…' : ready ? 'Connected' : 'Not confirmed'}</dd></div><div><dt><FileText size={19} aria-hidden="true" />Application version</dt><dd>{version.data?.version || 'Not available'}</dd></div><div><dt>Environment</dt><dd>{version.data?.environment || 'Not available'}</dd></div></dl>
      {(readiness.isError || version.isError) && <Alert variant="error">The connection could not be confirmed. Start the local database and backend, then check again.</Alert>}
    </Card>
    <Alert variant="info">This page checks service availability. It does not report lending outcomes or application decisions.</Alert>
  </div>
}

const roles = ['APPLICANT', 'LOAN_OFFICER', 'RISK_ANALYST', 'ADMINISTRATOR', 'QA_ENGINEER']

export function UsersPage() {
  const { user, reload } = useAuth()
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [editing, setEditing] = useState<auth.UserAccount | null>(null)
  const [selectedRoles, setSelectedRoles] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const users = useQuery({ queryKey: ['users', user?.user_id, page], queryFn: () => auth.listUsers(page, 10) })
  async function mutate(operation: () => Promise<auth.UserAccount>, targetId: string, message: string) {
    setBusy(true); setError(''); setSuccess('')
    try {
      await operation(); setSuccess(message); setEditing(null)
      if (targetId === user?.user_id) { await reload() }
      else { await queryClient.invalidateQueries({ queryKey: ['users'] }) }
    } catch (failure) { setError(errorMessage(failure)) }
    finally { setBusy(false) }
  }
  return <div className="page-stack">
    <PageHeader eyebrow="ADMINISTRATION" title="Users" description="Manage account status and assigned roles." />
    {error && <Alert variant="error">{error}</Alert>}{success && <Alert variant="success">{success}</Alert>}
    {users.isError ? <Card><Alert variant="error">{errorMessage(users.error)}</Alert><Button variant="secondary" onClick={() => { void users.refetch() }}>Try again</Button></Card> : <Card title="User accounts" description={users.data ? `${users.data.total} account${users.data.total === 1 ? '' : 's'}` : 'Loading accounts…'}>
      <div className="table-wrap"><table className="data-table"><caption className="sr-only">User account names, emails, roles and status</caption><thead><tr><th scope="col">Account</th><th scope="col">Roles</th><th scope="col">Status</th><th scope="col">Actions</th></tr></thead><tbody>
        {users.data?.items.map(account => <tr key={account.id}><td><strong>{account.full_name}</strong><br /><span className="body-muted">{account.email}</span></td><td><div className="role-list">{account.roles.map(role => <Badge key={role}>{roleLabel(role)}</Badge>)}</div></td><td><Badge tone={account.is_active ? 'success' : 'warning'}>{account.is_active ? 'Active' : 'Inactive'}</Badge></td><td><div className="table-actions"><Button variant="secondary" disabled={busy} aria-label={`Edit roles for ${account.email}`} onClick={() => { setEditing(account); setSelectedRoles(account.roles); setError(''); setSuccess('') }}>Edit roles</Button><Button variant={account.is_active ? 'danger' : 'secondary'} disabled={busy} aria-label={`${account.is_active ? 'Deactivate' : 'Activate'} ${account.email}`} onClick={() => { void mutate(() => auth.updateUserStatus(account.id, !account.is_active), account.id, 'Account status updated.') }}>{account.is_active ? 'Deactivate' : 'Activate'}</Button></div></td></tr>)}
      </tbody></table></div>
      {users.data?.items.length === 0 && <EmptyState title="No accounts found" description="There are no accounts on this page." />}
      <div className="pagination"><Button variant="secondary" disabled={page === 1 || users.isFetching} onClick={() => setPage(value => value - 1)}>Previous</Button><span>Page {page}</span><Button variant="secondary" disabled={!users.data || page * 10 >= users.data.total || users.isFetching} onClick={() => setPage(value => value + 1)}>Next</Button></div>
    </Card>}
    {editing && <Card title="Edit roles" description={`Account: ${editing.email}`}>
      <form className="form-stack" onSubmit={event => { event.preventDefault(); if (selectedRoles.length) void mutate(() => auth.updateUserRoles(editing.id, selectedRoles), editing.id, 'Account roles updated. Existing sessions were revoked.') }}>
        <fieldset><legend>Assigned roles</legend><div className="role-options">{roles.map(role => <label className="checkbox-field" key={role}><input type="checkbox" checked={selectedRoles.includes(role)} onChange={event => setSelectedRoles(current => event.target.checked ? [...current, role] : current.filter(value => value !== role))} /><span>{roleLabel(role)}</span></label>)}</div></fieldset>
        {!selectedRoles.length && <Alert variant="error">Select at least one role.</Alert>}
        <p className="body-muted">Changing roles revokes this account’s existing sessions.</p>
        <div className="form-actions"><Button type="submit" busy={busy} disabled={!selectedRoles.length}>Save roles</Button><Button variant="secondary" disabled={busy} onClick={() => setEditing(null)}>Cancel</Button></div>
      </form>
    </Card>}
  </div>
}

export function ComponentsPage() {
  const [notice, setNotice] = useState(false)
  return <div className="page-stack">
    <PageHeader eyebrow="DESIGN SYSTEM" title="Components" description="Shared foundations for a consistent, accessible experience." />
    <div className="two-column">
      <Card title="Buttons" description="Clear actions with visible keyboard focus."><div className="flex flex-wrap items-center gap-3"><Button onClick={() => setNotice(true)}>Primary action</Button><Button variant="secondary" onClick={() => setNotice(true)}>Secondary action</Button><Button variant="ghost" onClick={() => setNotice(true)}>Quiet action</Button><Button disabled>Unavailable</Button></div>{notice && <Alert variant="success">Example action completed. No account data was changed.</Alert>}</Card>
      <Card title="Status labels" description="Status is communicated with text as well as color."><div className="flex flex-wrap gap-3"><Badge tone="success">Verified</Badge><Badge tone="warning">Needs attention</Badge><Badge tone="info">Information</Badge><Badge>Neutral</Badge></div></Card>
      <Card title="Form controls" description="Labels, hints and validation stay with their fields."><div className="form-stack"><Input label="Example name" placeholder="Your full name" hint="This is a component preview." /><Input label="Example validation" error="Enter a value to continue." aria-invalid="true" /><label className="field"><span className="field-label">Example notification</span><select className="native-select" defaultValue="email"><option value="email">Email notification</option><option value="none">No notification</option></select></label><label className="checkbox-field"><input type="checkbox" defaultChecked /><span>Example preference</span></label></div></Card>
      <Card title="Feedback"><div className="page-stack"><Alert variant="info">Helpful context appears where it matters.</Alert><Alert variant="success">Your changes have been saved.</Alert><Alert variant="error">Something needs attention. Try the action again.</Alert></div></Card>
    </div>
    <Card title="Color foundations" description="A focused palette for navigation, actions and feedback."><div className="design-swatches">{[['Navy', '#101e36'], ['Cobalt', '#315af5'], ['Teal', '#087d68'], ['Slate', '#526078']].map(([name, color]) => <div className="swatch" key={name}><span style={{ backgroundColor: color }} aria-hidden="true" /><strong>{name}</strong><span className="body-muted">{color}</span></div>)}</div></Card>
  </div>
}

export function PrivacyPage() {
  return <div className="page-stack"><PageHeader eyebrow="DEMONSTRATION NOTICE" title="Privacy terms" description="How information is used in this educational project." /><Card><div className="page-stack"><p>Use synthetic names, email addresses and account information. Do not submit real financial, identity or banking information.</p><p>Your account details are stored in the local project database. Passwords are hashed. Verification and recovery messages are captured locally; this demonstration does not send external email.</p><p>Session cookies support sign-in and request protection. Access and refresh credentials are not stored in browser local storage. An administrator can change roles or deactivate an account.</p><p>This project demonstrates software and testing techniques. It does not provide real credit, lending decisions or financial advice.</p><Link to="/register" className="inline-link">Back to account registration</Link></div></Card></div>
}
