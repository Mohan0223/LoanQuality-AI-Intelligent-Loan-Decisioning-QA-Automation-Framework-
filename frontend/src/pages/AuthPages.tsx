import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { Fingerprint, LockKeyhole, ShieldCheck } from 'lucide-react'
import { useAuth } from '../auth/AuthProvider'
import { Alert, Button, Input, PasswordField } from '../components/ui'
import { errorMessage } from '../services/api'
import * as auth from '../services/auth'

export function safeDestination(value: unknown): string {
  if (typeof value !== 'string') return '/overview'
  const known = ['/overview', '/profile', '/security', '/users', '/products', '/applications', '/applications/new', '/applicant-profile', '/emi-calculator']
  const application = /^\/applications\/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?:\/(?:edit|kyc))?$/i
  return known.includes(value) || application.test(value) ? value : '/overview'
}

export function AuthLayout({ children }: { children: ReactNode }) {
  return <div className="auth-layout">
    <a className="skip-link" href="#main-content">Skip to content</a>
    <aside className="auth-aside">
      <Link to="/sign-in" className="auth-brand" aria-label="LoanQuality AI home">
        <span className="brand-symbol"><ShieldCheck size={24} aria-hidden="true" /></span>
        <span>LoanQuality <strong>AI</strong></span>
      </Link>
      <div className="auth-aside-copy">
        <p className="eyebrow">YOUR ACCOUNT. YOUR NEXT STEP.</p>
        <h2 className="auth-aside-title">Clarity starts<br />with confidence.</h2>
        <p>A simple, secure space to manage your account and prepare for your loan journey.</p>
        <div className="auth-feature"><Fingerprint aria-hidden="true" /><div><strong>Built around you</strong><p>Your profile and account settings, in one place.</p></div></div>
        <div className="auth-feature"><LockKeyhole aria-hidden="true" /><div><strong>Protected from the start</strong><p>Verified accounts and secure, expiring sessions.</p></div></div>
      </div>
      <p className="auth-aside-note">Independent educational project · Synthetic data only</p>
    </aside>
    <main id="main-content" className="auth-main" tabIndex={-1}>
      <div className="auth-card">{children}</div>
      <footer className="auth-footer"><Link to="/system-status">System status</Link><span aria-hidden="true">·</span><Link to="/design-system">Components</Link></footer>
    </main>
  </div>
}

function FormHeading({ title, children }: { title: string; children: ReactNode }) {
  return <header className="auth-heading"><p className="eyebrow">LOANQUALITY AI</p><h1>{title}</h1><p>{children}</p></header>
}

function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  async function run(operation: () => Promise<void>) {
    if (busy) return
    setBusy(true); setError(''); setSuccess('')
    try { await operation() } catch (failure) { setError(errorMessage(failure)) }
    finally { setBusy(false) }
  }
  return { busy, error, success, setError, setSuccess, run }
}

export function SignInPage() {
  const { signIn, status, error: connectionError } = useAuth()
  const action = useAction()
  const location = useLocation()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const message = (location.state as { message?: string } | null)?.message
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void action.run(async () => {
      await signIn(email, password)
      setPassword('')
      navigate(safeDestination((location.state as { from?: unknown } | null)?.from), { replace: true })
    })
  }
  return <AuthLayout>
    <FormHeading title="Welcome back">Sign in to your LoanQuality account.</FormHeading>
    {message && <Alert variant="success">{message}</Alert>}
    {status === 'unavailable' && <Alert variant="error">{connectionError || 'The service is unavailable. Try again shortly.'}</Alert>}
    {action.error && <Alert variant="error">{action.error}</Alert>}
    <form className="form-stack" onSubmit={submit}>
      <Input label="Email address" type="email" autoComplete="username" required maxLength={254} value={email} onChange={event => setEmail(event.target.value)} />
      <PasswordField label="Password" autoComplete="current-password" required minLength={12} maxLength={128} value={password} onChange={event => setPassword(event.target.value)} />
      <div className="auth-links"><span>Use your verified email address.</span><Link to="/forgot-password">Forgot password?</Link></div>
      <Button type="submit" busy={action.busy}>{action.busy ? 'Signing in…' : 'Sign in'}</Button>
    </form>
    <p className="auth-switch">New to LoanQuality? <Link to="/register">Create an account</Link></p>
    <p className="auth-switch body-muted">Have a verification token? <Link to="/verify-email">Verify your email</Link></p>
  </AuthLayout>
}

export function RegisterPage() {
  const action = useAction()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [accepted, setAccepted] = useState(false)
  const [confirmationError, setConfirmationError] = useState('')
  const [created, setCreated] = useState(false)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setConfirmationError('')
    if (password !== confirmation) { setConfirmationError('Passwords must match.'); return }
    void action.run(async () => {
      await auth.register({ full_name: name, email, password, confirm_password: confirmation, accepted_privacy_terms: accepted })
      setPassword(''); setConfirmation(''); setCreated(true)
    })
  }
  return <AuthLayout>
    <FormHeading title="Create your account">A few details to get you started.</FormHeading>
    {created ? <div className="page-stack">
      <Alert variant="success" title="Account created">Verify your email before signing in. A verification message has been requested.</Alert>
      <p className="body-muted">This demonstration captures email locally. Use the verification token from your local message; no external email is sent.</p>
      <Link className="button button-primary" to="/verify-email" state={{ email }}>Verify your email</Link>
      <Link className="inline-link" to="/sign-in">Back to sign in</Link>
    </div> : <>
      {action.error && <Alert variant="error">{action.error}</Alert>}
      <form className="form-stack" onSubmit={submit}>
        <Input label="Full name" autoComplete="name" required minLength={1} maxLength={160} value={name} onChange={event => setName(event.target.value)} />
        <Input label="Email address" type="email" autoComplete="email" required maxLength={254} value={email} onChange={event => setEmail(event.target.value)} />
        <PasswordField label="Password" autoComplete="new-password" required minLength={12} maxLength={128} hint="Use 12–128 characters. Spaces are preserved." value={password} onChange={event => setPassword(event.target.value)} />
        <PasswordField label="Confirm password" autoComplete="new-password" required minLength={12} maxLength={128} error={confirmationError} value={confirmation} onChange={event => { setConfirmation(event.target.value); setConfirmationError('') }} />
        <label className="checkbox-field"><input type="checkbox" required checked={accepted} onChange={event => setAccepted(event.target.checked)} /><span>I accept the <Link to="/privacy" target="_blank" rel="noopener noreferrer">demonstration privacy terms</Link>.</span></label>
        <Button type="submit" busy={action.busy}>{action.busy ? 'Creating account…' : 'Create account'}</Button>
      </form>
      <p className="auth-switch">Already have an account? <Link to="/sign-in">Sign in</Link></p>
    </>}
  </AuthLayout>
}

export function VerifyEmailPage() {
  const action = useAction()
  const resend = useAction()
  const location = useLocation()
  const [token, setToken] = useState('')
  const [email, setEmail] = useState((location.state as { email?: string } | null)?.email || '')
  const [verified, setVerified] = useState(false)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void action.run(async () => { await auth.verifyEmail(token.trim()); setToken(''); setVerified(true) })
  }
  return <AuthLayout>
    <FormHeading title="Verify your email">One last check before you sign in.</FormHeading>
    {verified ? <div className="page-stack"><Alert variant="success">Email verified. You can now sign in.</Alert><Link className="button button-primary" to="/sign-in">Continue to sign in</Link></div> : <>
      <p className="body-muted">Paste the verification token from your local demonstration email. Tokens expire after 60 minutes.</p>
      {action.error && <Alert variant="error">{action.error}</Alert>}
      <form className="form-stack" onSubmit={submit}>
        <PasswordField label="Verification token" autoComplete="off" required minLength={32} maxLength={256} value={token} onChange={event => setToken(event.target.value)} />
        <Button type="submit" busy={action.busy}>{action.busy ? 'Verifying…' : 'Verify email'}</Button>
      </form>
      <div className="auth-divider" />
      <h3>Need a new token?</h3>
      {resend.error && <Alert variant="error">{resend.error}</Alert>}
      {resend.success && <Alert variant="success">{resend.success}</Alert>}
      <form className="form-stack" onSubmit={event => { event.preventDefault(); void resend.run(async () => { await auth.resendVerification(email); resend.setSuccess('If the account is eligible, a new verification message will be available locally.') }) }}>
        <Input label="Email address" type="email" required autoComplete="email" maxLength={254} value={email} onChange={event => setEmail(event.target.value)} />
        <Button type="submit" variant="secondary" busy={resend.busy}>Send a new verification token</Button>
      </form>
    </>}
    <p className="auth-switch"><Link to="/sign-in">Back to sign in</Link></p>
  </AuthLayout>
}

export function ForgotPasswordPage() {
  const action = useAction()
  const [email, setEmail] = useState('')
  return <AuthLayout>
    <FormHeading title="Forgot your password?">We’ll help you get back to your account.</FormHeading>
    {action.error && <Alert variant="error">{action.error}</Alert>}
    {action.success && <Alert variant="success">{action.success}</Alert>}
    <form className="form-stack" onSubmit={event => { event.preventDefault(); void action.run(async () => { await auth.forgotPassword(email); action.setSuccess('If the account is eligible, a password reset message will be available locally.') }) }}>
      <Input label="Email address" type="email" autoComplete="email" required maxLength={254} value={email} onChange={event => setEmail(event.target.value)} />
      <Button type="submit" busy={action.busy}>{action.busy ? 'Requesting reset…' : 'Request password reset'}</Button>
    </form>
    <p className="auth-switch">Already have a token? <Link to="/reset-password">Reset your password</Link></p>
    <p className="auth-switch"><Link to="/sign-in">Back to sign in</Link></p>
  </AuthLayout>
}

export function ResetPasswordPage() {
  const action = useAction()
  const { reload } = useAuth()
  const navigate = useNavigate()
  const [token, setToken] = useState('')
  const [password, setPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [confirmationError, setConfirmationError] = useState('')
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (password !== confirmation) { setConfirmationError('Passwords must match.'); return }
    void action.run(async () => {
      await auth.resetPassword(token.trim(), password, confirmation)
      setToken(''); setPassword(''); setConfirmation('')
      await reload()
      navigate('/sign-in', { replace: true, state: { message: 'Password reset. Sign in with your new password.' } })
    })
  }
  return <AuthLayout>
    <FormHeading title="Reset your password">Choose a new password for your account.</FormHeading>
    <p className="body-muted">Use the reset token from your local message. Reset tokens expire after 15 minutes.</p>
    {action.error && <Alert variant="error">{action.error}</Alert>}
    <form className="form-stack" onSubmit={submit}>
      <PasswordField label="Reset token" autoComplete="off" required minLength={32} maxLength={256} value={token} onChange={event => setToken(event.target.value)} />
      <PasswordField label="New password" autoComplete="new-password" minLength={12} maxLength={128} required hint="Use 12–128 characters." value={password} onChange={event => setPassword(event.target.value)} />
      <PasswordField label="Confirm new password" autoComplete="new-password" minLength={12} maxLength={128} required error={confirmationError} value={confirmation} onChange={event => { setConfirmation(event.target.value); setConfirmationError('') }} />
      <Button type="submit" busy={action.busy}>{action.busy ? 'Resetting password…' : 'Reset password'}</Button>
    </form>
    <p className="auth-switch"><Link to="/sign-in">Back to sign in</Link></p>
  </AuthLayout>
}
