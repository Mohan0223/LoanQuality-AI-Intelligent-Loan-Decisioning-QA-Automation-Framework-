import { Component, lazy, Suspense, useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, Navigate, NavLink, Outlet, Route, Routes, useLocation, useNavigate } from 'react-router'
import { Activity, Banknote, Blocks, Calculator, ChevronRight, FileText, LayoutDashboard, LogOut, Menu, Settings2, ShieldCheck, UserRound, Users, X } from 'lucide-react'
import { useAuth } from './auth/AuthProvider'
import { Brand } from './components/Brand'
import { Alert, Badge, Button, Card, EmptyState, Spinner } from './components/ui'
import { errorMessage } from './services/api'
import { ForgotPasswordPage, RegisterPage, ResetPasswordPage, SignInPage, VerifyEmailPage } from './pages/AuthPages'
import { ComponentsPage, OverviewPage, PrivacyPage, ProfilePage, SecurityPage, SystemStatusPage, UsersPage } from './pages/WorkspacePages'
import { ApplicantProfilePage, ApplicationDetailPage, ApplicationsPage, EditApplicationPage, NewApplicationPage, ProductsPage } from './pages/LoanPages'
import { EmiCalculatorPage } from './pages/FinancePages'
import { KycPage } from './pages/KycPage'
import { ReviewDetailPage, ReviewsPage } from './pages/ReviewPages'
const ReviewAdministrationPage = lazy(() => import('./pages/ReviewAdministrationPage').then(module => ({ default: module.ReviewAdministrationPage })))

const titles: Record<string, string> = {
  '/sign-in': 'Sign in', '/register': 'Create account', '/verify-email': 'Verify email',
  '/forgot-password': 'Password recovery', '/reset-password': 'Reset password',
  '/overview': 'Overview', '/profile': 'Profile', '/security': 'Security', '/users': 'Users',
  '/system-status': 'System status', '/design-system': 'Components', '/privacy': 'Privacy terms',
  '/products': 'Loan products', '/applications': 'Applications', '/applications/new': 'New application',
  '/applicant-profile': 'Applicant profile', '/emi-calculator': 'EMI calculator',
  '/reviews': 'Assigned reviews',
  '/review-assignments': 'Review assignments',
}

function pageTitle(pathname: string): string {
  if (titles[pathname]) return titles[pathname]
  if (/^\/reviews\/[^/]+$/.test(pathname)) return 'Review details'
  if (/^\/applications\/[^/]+\/kyc$/.test(pathname)) return 'Synthetic KYC'
  if (/^\/applications\/[^/]+\/edit$/.test(pathname)) return 'Edit application'
  if (/^\/applications\/[^/]+$/.test(pathname)) return 'Application details'
  return 'Page not found'
}

function RouteFocus() {
  const { pathname } = useLocation()
  useEffect(() => {
    document.title = `LoanQuality AI | ${pageTitle(pathname)}`
    window.scrollTo(0, 0)
    const frame = requestAnimationFrame(() => {
      const heading = document.querySelector<HTMLElement>('main h1')
      if (heading) { heading.tabIndex = -1; heading.focus({ preventScroll: true }) }
    })
    return () => cancelAnimationFrame(frame)
  }, [pathname])
  return null
}

function LoadingPage() {
  return <main className="full-page-loading" id="main-content"><Spinner label="Checking your session…" /></main>
}

function RequireAuth() {
  const { user, status, error, reload } = useAuth()
  const location = useLocation()
  if (status === 'loading') return <LoadingPage />
  if (status === 'unavailable') return <AppShell><Card title="Connection unavailable"><Alert variant="error">{error || 'The service could not be reached.'}</Alert><p>{user ? 'Check the local services, then try again. Your account has not been signed out.' : 'Your session could not be checked. Try again when the service is available.'}</p><Button onClick={() => { void reload() }}>Try again</Button></Card></AppShell>
  if (!user || status !== 'authenticated') return <Navigate to="/sign-in" state={{ from: location.pathname, message: error || undefined }} replace />
  return <AppShell key={user.user_id}><Outlet /></AppShell>
}

function RequireAdministrator() {
  const { user } = useAuth()
  return user?.roles.includes('ADMINISTRATOR') && user.permissions.includes('user:manage')
    ? <UsersPage />
    : <Card><EmptyState title="Access restricted" description="Your account does not have access to user administration."><Link className="button button-secondary" to="/overview">Back to overview</Link></EmptyState></Card>
}

function RequireApplicant({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  return user?.roles.includes('APPLICANT') && user.permissions.includes('loan:read_own')
    ? children
    : <Card><EmptyState title="Access restricted" description="Loan applications are available to applicant accounts."><Link className="button button-secondary" to="/overview">Back to overview</Link></EmptyState></Card>
}

function RequireReviewer({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  return user?.roles.some(role => ['LOAN_OFFICER', 'RISK_ANALYST'].includes(role)) && user.permissions.includes('review:read_assigned')
    ? children
    : <Card><EmptyState title="Access restricted" description="Assigned reviews are available only to authorized review staff." /></Card>
}

function RequireReviewAdministrator() {
  const { user } = useAuth()
  return user?.roles.includes('ADMINISTRATOR') && user.permissions.includes('permission:grant')
    ? <Suspense fallback={<Spinner label="Loading review configuration?" />}><ReviewAdministrationPage /></Suspense>
    : <Card><EmptyState title="Access restricted" description="Review configuration requires administrative grant authority." /></Card>
}

function RequireProductRead() {
  const { user } = useAuth()
  return user?.permissions.includes('product:read') ? <ProductsPage />
    : <Card><EmptyState title="Access restricted" description="Your account cannot view loan products." /></Card>
}

function RequireCalculator() {
  const { user } = useAuth()
  return user?.permissions.includes('product:read') ? <EmiCalculatorPage />
    : <Card><EmptyState title="Access restricted" description="Your account cannot use the financial calculator." /></Card>
}

function AppShell({ children }: { children: ReactNode }) {
  const { user, signOut } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const sidebar = useRef<HTMLElement>(null)
  const toggle = useRef<HTMLButtonElement>(null)
  const restoreFocus = useRef(false)
  const admin = user?.roles.includes('ADMINISTRATOR') && user.permissions.includes('user:manage')
  function closeMenu() { restoreFocus.current = true; setOpen(false) }
  useEffect(() => { setOpen(false) }, [location.pathname])
  useEffect(() => {
    const screen = window.matchMedia('(min-width: 900px)')
    const resize = () => { if (screen.matches) setOpen(false) }
    screen.addEventListener('change', resize)
    return () => screen.removeEventListener('change', resize)
  }, [])
  useEffect(() => {
    if (!open) {
      if (restoreFocus.current) { toggle.current?.focus(); restoreFocus.current = false }
      return
    }
    sidebar.current?.querySelector<HTMLAnchorElement>('nav a')?.focus()
    function keyboard(event: KeyboardEvent) {
      if (event.key === 'Escape') { event.preventDefault(); closeMenu(); return }
      if (event.key !== 'Tab') return
      const controls = sidebar.current?.querySelectorAll<HTMLElement>('a[href], button:not([disabled])')
      if (!controls?.length) return
      const first = controls[0], last = controls[controls.length - 1]
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus() }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus() }
    }
    document.addEventListener('keydown', keyboard)
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { document.removeEventListener('keydown', keyboard); document.body.style.overflow = previousOverflow }
  }, [open])
  async function logout() {
    setBusy(true); setError('')
    try { await signOut(); navigate('/sign-in', { replace: true, state: { message: 'You have signed out.' } }) }
    catch (failure) { setError(errorMessage(failure)) }
    finally { setBusy(false) }
  }
  return <div className={`app-frame ${open ? 'menu-open' : ''}`}>
    <a className="skip-link" href="#main-content">Skip to content</a>
    <aside className="sidebar" id="primary-navigation" ref={sidebar} aria-label="Workspace sidebar">
      <Link to={user ? '/overview' : '/sign-in'} className="sidebar-brand" aria-label="LoanQuality AI home"><Brand inverse /></Link>
      <nav className="sidebar-nav" aria-label="Main navigation">
        <p className="nav-section-label">WORKSPACE</p>
        {user ? <>
          <NavLink className="nav-item" to="/overview"><LayoutDashboard size={19} aria-hidden="true" />Overview</NavLink>
          <NavLink className="nav-item" to="/profile"><Settings2 size={19} aria-hidden="true" />Profile</NavLink>
          <NavLink className="nav-item" to="/security"><ShieldCheck size={19} aria-hidden="true" />Security</NavLink>
          {user.permissions.includes('product:read') && <NavLink className="nav-item" to="/products"><Banknote size={19} aria-hidden="true" />Loan products</NavLink>}
          {user.permissions.includes('product:read') && <NavLink className="nav-item" to="/emi-calculator"><Calculator size={19} aria-hidden="true" />EMI calculator</NavLink>}
          {user.roles.includes('APPLICANT') && user.permissions.includes('loan:read_own') && <>
            <NavLink className="nav-item" to="/applications"><FileText size={19} aria-hidden="true" />Applications</NavLink>
            <NavLink className="nav-item" to="/applicant-profile"><UserRound size={19} aria-hidden="true" />Applicant profile</NavLink>
          </>}
          {admin && <NavLink className="nav-item" to="/users"><Users size={19} aria-hidden="true" />Users</NavLink>}
          {user.roles.includes('ADMINISTRATOR') && user.permissions.includes('permission:grant') && <NavLink className="nav-item" to="/review-assignments"><Users size={19} aria-hidden="true" />Review assignments</NavLink>}
          {user.roles.some(role => ['LOAN_OFFICER', 'RISK_ANALYST'].includes(role)) && user.permissions.includes('review:read_assigned') && <NavLink className="nav-item" to="/reviews"><FileText size={19} aria-hidden="true" />Assigned reviews</NavLink>}
        </> : <>
          <NavLink className="nav-item" to="/sign-in"><ShieldCheck size={19} aria-hidden="true" />Sign in</NavLink>
          <NavLink className="nav-item" to="/register"><Users size={19} aria-hidden="true" />Create account</NavLink>
        </>}
        <p className="nav-section-label nav-section-spaced">RESOURCES</p>
        <NavLink className="nav-item" to="/system-status"><Activity size={19} aria-hidden="true" />System status</NavLink>
        <NavLink className="nav-item" to="/design-system"><Blocks size={19} aria-hidden="true" />Components</NavLink>
      </nav>
      <div className="sidebar-bottom"><div className="sidebar-demo"><ShieldCheck size={20} aria-hidden="true" /><div><strong>Demonstration workspace</strong><p>Synthetic information only.</p></div></div>{user && <Button variant="ghost" busy={busy} onClick={() => { void logout() }}><LogOut size={18} aria-hidden="true" />Sign out</Button>}</div>
    </aside>
    {open && <button className="mobile-overlay" aria-label="Close navigation" onClick={closeMenu} />}
    <div className="workspace" inert={open || undefined}>
      <header className="workspace-header">
        <div className="header-title"><button className="button button-ghost mobile-nav-toggle" ref={toggle} aria-label={open ? 'Close navigation menu' : 'Open navigation menu'} aria-expanded={open} aria-controls="primary-navigation" onClick={() => setOpen(value => !value)}>{open ? <X aria-hidden="true" /> : <Menu aria-hidden="true" />}</button><span>Account workspace</span><ChevronRight size={14} aria-hidden="true" /><strong>{pageTitle(location.pathname)}</strong></div>
        <div className="header-actions"><Badge tone="info">Educational demo</Badge>{user ? <Link className="avatar" to="/profile" aria-label="Open profile">{user.full_name.split(/\s+/).filter(Boolean).slice(0, 2).map(part => part[0]).join('').toUpperCase()}</Link> : <Link className="inline-link" to="/sign-in">Sign in</Link>}</div>
      </header>
      <main id="main-content" className="workspace-main" tabIndex={-1}>{error && <Alert variant="error">{error}</Alert>}{children}</main>
      <footer className="workspace-footer"><span>LoanQuality AI · Independent educational project</span><Link to="/privacy">Privacy terms</Link></footer>
    </div>
  </div>
}

function HomePage() {
  const { status } = useAuth()
  return status === 'loading' ? <LoadingPage /> : <Navigate to={status === 'authenticated' ? '/overview' : '/sign-in'} replace />
}

class RenderBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() {
    if (this.state.failed) return <main className="full-page-loading"><Card title="This page could not be displayed"><p>Please reload the page to continue.</p><Button onClick={() => window.location.reload()}>Reload page</Button></Card></main>
    return this.props.children
  }
}

export default function Portal() {
  return <RenderBoundary><RouteFocus /><Routes>
    <Route path="/" element={<HomePage />} />
    <Route path="/sign-in" element={<SignInPage />} />
    <Route path="/register" element={<RegisterPage />} />
    <Route path="/verify-email" element={<VerifyEmailPage />} />
    <Route path="/forgot-password" element={<ForgotPasswordPage />} />
    <Route path="/reset-password" element={<ResetPasswordPage />} />
    <Route element={<RequireAuth />}>
      <Route path="/overview" element={<OverviewPage />} />
      <Route path="/profile" element={<ProfilePage />} />
      <Route path="/security" element={<SecurityPage />} />
      <Route path="/users" element={<RequireAdministrator />} />
      <Route path="/reviews" element={<RequireReviewer><ReviewsPage /></RequireReviewer>} />
      <Route path="/review-assignments" element={<RequireReviewAdministrator />} />
      <Route path="/reviews/:id" element={<RequireReviewer><ReviewDetailPage /></RequireReviewer>} />
      <Route path="/products" element={<RequireProductRead />} />
      <Route path="/emi-calculator" element={<RequireCalculator />} />
      <Route path="/applications" element={<RequireApplicant><ApplicationsPage /></RequireApplicant>} />
      <Route path="/applications/new" element={<RequireApplicant><NewApplicationPage /></RequireApplicant>} />
      <Route path="/applications/:id" element={<RequireApplicant><ApplicationDetailPage /></RequireApplicant>} />
      <Route path="/applications/:id/edit" element={<RequireApplicant><EditApplicationPage /></RequireApplicant>} />
      <Route path="/applications/:id/kyc" element={<RequireApplicant><KycPage /></RequireApplicant>} />
      <Route path="/applicant-profile" element={<RequireApplicant><ApplicantProfilePage /></RequireApplicant>} />
    </Route>
    <Route path="/system-status" element={<AppShell><SystemStatusPage /></AppShell>} />
    <Route path="/design-system" element={<AppShell><ComponentsPage /></AppShell>} />
    <Route path="/privacy" element={<AppShell><PrivacyPage /></AppShell>} />
    <Route path="*" element={<AppShell><Card><EmptyState title="Page not found" description="This page does not exist. Choose a page from the navigation to continue."><Link className="button button-primary" to="/">Back to home</Link></EmptyState></Card></AppShell>} />
  </Routes></RenderBoundary>
}
