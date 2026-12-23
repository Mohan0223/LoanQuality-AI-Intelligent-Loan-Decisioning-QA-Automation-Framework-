# Phase 4: frontend design system and account portal

Updated **2 December 2026, Asia/Calcutta**. Phase 4 connects the React frontend to the verified account APIs and adds shared layouts, routing, forms and feedback. Loan submission, financial calculations and decision results remain later phases. The Overview page represents that limit with an explicit empty state; it does not supply fabricated applications or statistics.

This is local repository work. No Site was registered, uploaded or hosted. Exact executed checks, failures, fixes and remaining limits are recorded in [Phase 4 verification](../testing/phase-4-verification.md). Read that record for final totals rather than treating this implementation guide as test evidence.

## Stack and configuration

The existing React 19.3.1, TypeScript 7.0.2, Vite 8.4.0 and Node 24 setup is preserved. New exact pins are **Tailwind CSS 4.3.5**, **@tailwindcss/vite 4.3.5** and **React Router 8.5.3**. `frontend/package-lock.json` records the resolved dependency graph; use `npm ci` for a repeatable installation.

Tailwind runs through the Vite plugin and the stylesheet's `@import 'tailwindcss'`. Theme values live in the CSS `@theme` block; this configuration does not require a legacy Tailwind configuration file. The integration follows [Tailwind's Vite instructions](https://tailwindcss.com/docs/installation/using-vite). `BrowserRouter`, `Routes`, `Route`, `NavLink`, `Outlet` and navigation hooks use the declarative routing approach described in [React Router's installation guide](https://reactrouter.com/start/declarative/installation).

React Query supplies server-state queries and clears cached identity-dependent data when the account changes or the session ends. Axios sends cookies with requests. The existing Lucide package supplies icons; no external image or font service is required. The system font stack starts with Segoe UI.

Normal development uses the frontend at `http://127.0.0.1:5173`. Its Vite proxy sends `/api` and `/health` to the development API at `http://127.0.0.1:8000`. The browser verifier supplies `VITE_API_BASE_URL=http://127.0.0.1:8001` to its own Vite process and runs against the isolated test API. `VITE_API_BASE_URL` is public configuration; it must never contain a credential. Keep one hostname throughout a session because `localhost` and `127.0.0.1` have separate cookie stores.

A production build is a build check, not a deployment. Serving `dist` outside this local setup would require an appropriate API/reverse-proxy configuration and its own hosting/security verification.

## Pages and routing

| Route | Implemented purpose | Access |
| --- | --- | --- |
| `/` | Chooses the account overview or sign-in page after checking the session. | Public entry. |
| `/sign-in` | Email/password sign-in with recovery and verification links. | Public. |
| `/register` | Full name, email, password/confirmation and demonstration privacy acceptance. | Public. |
| `/verify-email` | Manual local verification token and resend request. | Public. |
| `/forgot-password` | Generic eligible-or-unknown reset request. | Public. |
| `/reset-password` | Manual local reset token and new password/confirmation. | Public. |
| `/overview` | Current account/verification/role information and an honest application empty state. | Authenticated. |
| `/profile` | Own account details and permitted full-name update; email is read-only. | Authenticated; mutation permission remains server-enforced. |
| `/security` | Current-password confirmation and password change. | Authenticated. |
| `/users` | Paginated account list, activation/deactivation and role assignment. | Administrator plus current `user:manage` for entry; each API mutation enforces its required permission. |
| `/system-status` | Real API/database availability, version and connection retry. | Public. |
| `/design-system` | Working examples of buttons, fields, badges, feedback and palette. | Public. |
| `/privacy` | Demonstration data-use notice. | Public. |
| Any unknown path | Visible page-not-found recovery. | Public. |

Protected navigation waits for the initial session check. An unauthenticated visit retains an internal destination in router state so sign-in can return to the requested account page. Only the fixed `/overview`, `/profile`, `/security` and `/users` destinations are accepted. Query-string return targets are not used. Browser URLs and router state do not carry verification/reset credentials; those values are entered only in the dedicated masked form controls.

Frontend route checks and hidden administration navigation improve the experience; they do not grant access. The backend rechecks the current account, session, role and permission for every protected operation. An Applicant entering `/users` directly sees an access restriction. Administrator role/status changes revoke affected server credentials. Base Administrator remains a configuration role and receives no implicit decision override.

## Forms and local account journeys

Registration uses required fields, email input semantics, bounded password lengths and confirmation feedback. The backend remains authoritative for normalized email uniqueness, Unicode/name validation, privacy acceptance and role assignment. Password whitespace is preserved. Public registration cannot select a role.

After registration, use the verification token from the ignored local `.eml` capture under `.local/mail/development`. The verification page accepts the token in a masked field with an explicit visibility control. A resend request uses the same generic eligible-or-unknown response as the API. This local provider does not send external email. See [the authentication guide](../authentication/phase-3-authentication.md) for inspecting local mail and notification retry metadata without printing credentials into logs or reports.

Password recovery similarly uses the local reset token in the reset form. The token is submitted in the request body and never added to the page URL. A successful reset clears credentials and leads back to sign-in. Changing a password requires the current password and signs out existing sessions. Profile forms submit only the permitted `full_name` field; email and role assignments cannot be edited through profile input.

Forms show pending actions and disable their submit button while the request is running. Validation messages remain with the relevant field where applicable; API failures use safe, fixed messages. The HTTP error object keeps only safe status/code/correlation metadata, rather than retaining an Axios request and its submitted body. The service-unavailable state offers retry and is kept separate from a confirmed expired/signed-out session.

The demonstration privacy notice explains synthetic data, local account storage, hashed passwords, captured mail and cookies. It is project documentation, not a claim of legal compliance or a real lending service.

## Cookie sessions and request behavior

The browser sends HttpOnly access/refresh cookies with credentials enabled. Access and refresh values are not returned to page code by this frontend and are not written to `localStorage` or `sessionStorage`. Password and account-token inputs remain only in component/request memory and are cleared on successful completion or discarded on page unmount.

Every unsafe account request first obtains a current signed CSRF response value. The header contains that complete value. The CSRF cookie's `/api/v1` path is intentionally different from frontend page paths, so the client does not attempt to recover it from `document.cookie`. Protected mutations also require the backend's current session binding. Missing session-bound CSRF can require a new sign-in; the client does not silently replace that protection.

An authenticated request first checks or recovers its session as appropriate. GET requests may retry once after session recovery. A mutation is never automatically replayed after an ambiguous network/server/authentication outcome: the user sees feedback and can review the result before submitting again. A wrong current password is a credential failure rather than an instruction to refresh a session.

Within a tab, refresh recovery shares one in-flight operation. Where the browser supports Web Locks, the client serializes its CSRF read and unsafe cookie-changing request across same-origin tabs. It checks whether another tab already restored access before rotating again. The fallback queue coordinates only requests within one tab; simultaneous tabs without Web Locks can still cause server-side replay revocation and require sign-in. This is a documented compatibility limit, not a weakened backend replay rule.

BroadcastChannel notifications announce only that the session changed. They carry no credential. Focus changes also revalidate an authenticated session, and optional channel failures do not turn a committed sign-in/sign-out into a reported failure. A changed account clears query cache; the keyed workspace also discards old account form state.

Frontend startup revealed a small backend integration issue: anonymous refresh attempts previously shared the digest of an empty credential as their rate-limit identity. The service now rejects a missing refresh credential with 401 before creating that shared identity bucket. Credential-bearing refresh requests keep their existing database rate limit and replay rules. The corresponding backend regression belongs to the Phase 4 verification record.

Allowed frontend origins can read the backend's `Retry-After` header. The portal uses that bounded value to display rate-limit waiting guidance. Late profile responses update only the same currently authenticated identity; a delayed response from a previous account cannot restore it after an account switch.

## Components, layout and accessibility scope

`components/ui.tsx` exports `Button`, `Input`, `PasswordField`, `Alert`, `Card`, `Badge`, `PageHeader`, `EmptyState` and `Spinner`. Buttons have explicit variants and busy/disabled behavior. Inputs generate stable label associations and connect hints/errors with `aria-describedby`; invalid fields expose `aria-invalid`. Password visibility controls are buttons with descriptive labels and pressed state. Status labels include text, and errors do not rely on color alone.

The desktop workspace uses a fixed navy sidebar, a white header and a light content canvas. At widths below 900 px, the sidebar becomes an off-canvas drawer. It traps keyboard focus while open, closes with Escape, restores focus to its toggle, and makes the background inert. Route changes close the drawer, update the document title and move reading focus into the new page. A skip link reaches the main content. Reduced-motion rules remove unnecessary animation.

Body text starts at 16 px and form labels at 14 px. Shared buttons and password controls have at least 44 px target height. Grids collapse as space narrows; role labels and long identifiers wrap. The browser suite reviews selected desktop/mobile journeys, not every page at every zoom level or assistive-technology configuration.

| Foundation | Source value/use |
| --- | --- |
| Navigation ink | `#101e36`, sidebar and authentication panel. |
| Primary action/focus | `#315af5`, with white action text. |
| Light brand background | `#eef2ff`, subtle action/status surfaces. |
| Workspace surface | `#f5f7fb`. |
| Body text | `#192940`. |
| Secondary text | `#59687e`. |
| Positive token | `#16715b`; actual alert/badge foreground/background pairs are set separately. |
| Cards | 12 px radius; decorative light borders. |
| Focus | Visible 3 px cobalt outline for interactive controls. |

Source-color relative-luminance calculations measured body text against the light canvas at approximately 13.67:1, secondary text against white at 5.67:1, white primary-button text against cobalt at 5.37:1, and normal navigation text against navy at 10.26:1. Input and secondary-action borders now use `#8190a5`, approximately 3.25:1 against white. These are specific pair checks. They do not establish full accessibility conformance, account for every state or replace rendered-page/keyboard review. W3C explains [minimum text contrast](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) and [meaningful non-text contrast](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html); measured verification scope is recorded with the results.

## Reproduce locally on Windows

Use **PowerShell** from the project root. For a fresh setup or upgrading the earlier phase's locked dependencies:

```powershell
Set-Location -LiteralPath 'D:/Automated Loan Decisioning QA Framework'
& './scripts/setup-local.ps1' -PythonExe 'D:/Anaconda/python.exe' -InstallDependencies
& './scripts/migrate-database.ps1' -Environment development
& './scripts/migrate-database.ps1' -Environment test
& './scripts/seed-data.ps1' -Environment development
& './scripts/seed-data.ps1' -Environment test
```

Setup preserves private keys/data and starts only the project cluster. Schema and reference data still use the explicit migration/seed commands. No default user or administrator is seeded. For subsequent starts with current dependencies, omit `-InstallDependencies`.

To install only the frontend lock or run its build check:

```powershell
Push-Location -LiteralPath './frontend'
try {
    & npm.cmd ci --cache '../.local/npm-cache'
    & npm.cmd run build
} finally { Pop-Location }
```

The build runs strict TypeScript checking before Vite output generation. It does not start the API or browser tests. With the project database running, execute the owned browser verifier from root:

```powershell
& './scripts/verify-phase4.ps1'
```

The runner requires ports **5173 and 8001** to be free, checks that the API identifies the isolated test environment, supplies a temporary per-run JWT/HMAC key, starts its own test API and Vite process, and stops those owned processes afterward. Test account cleanup is scoped to generated accounts after database/server identity checks. Private `.env` values are passed through process environment, not command-line arguments. Failure reports are retained separately. Existing runtime tables and reference seeds are not reset.

For interactive development, open two root PowerShell terminals and run one command in each:

```powershell
& './scripts/start-backend.ps1'
```

```powershell
& './scripts/start-frontend.ps1'
```

Open `http://127.0.0.1:5173/sign-in` or the public `/system-status` page. If an administrator is needed, use only the explicit interactive bootstrap described in the [authentication guide](../authentication/phase-3-authentication.md); this phase does not provision a standing administrator automatically. Stop foreground processes with Ctrl+C. When finished, `scripts/stop-local-database.ps1` stops only the project PostgreSQL cluster and preserves data.

## File responsibilities

| Files | Action | Purpose |
| --- | --- | --- |
| `frontend/package.json`; `package-lock.json` | Update | Pin router/Tailwind dependencies and resolved lock. |
| `frontend/vite.config.ts`; `src/styles.css` | Update | Vite Tailwind plugin, CSS theme/tokens, shared layouts and responsive/control styles. |
| `frontend/index.html`; `frontend/src/main.tsx`; `frontend/src/App.tsx` | Update | Portal title, router/auth/query providers and application entry. |
| `frontend/src/Portal.tsx` | Add | Routes, protected/admin entry, workspace navigation, focus handling and render fallback. |
| `frontend/src/components/ui.tsx`; `frontend/src/components/Brand.tsx` | Add | Reusable accessible primitives and consistent brand. |
| `frontend/src/pages/AuthPages.tsx` | Add | Sign-in, registration, verification, recovery/reset and public authentication layout. |
| `frontend/src/pages/WorkspacePages.tsx` | Add | Overview, profile/security, user administration, status, components and privacy notice. |
| `frontend/src/services/api.ts`; `frontend/src/services/auth.ts`; `frontend/src/auth/AuthProvider.tsx` | Update/add | Safe HTTP envelopes, cookie/CSRF synchronization, typed account operations and session/cache state. |
| `backend/app/services/authentication/service.py`; `backend/tests/test_authentication.py` | Update | Anonymous missing-refresh handling and its regression. |
| `qa/pages/portal.py`; `qa/tests/frontend/` | Add | Separate-environment browser account journeys and test-only fixtures. |
| `qa/tests/smoke/test_frontend.py` | Update | System-status regression on the new route. |
| `scripts/run_frontend_tests.py`; `scripts/verify-phase4.ps1` | Add | Owned test API/Vite lifecycle and browser verification entry. |

## Troubleshooting and limits

If a port is occupied, stop the process you started before running the verifier; the wrapper refuses to reuse an unknown server. If dependency imports fail, install from the lock instead of choosing new unverified versions. A frontend build failure is a TypeScript/Vite failure, not evidence that browser journeys passed.

For a connection error, visit `/system-status`, start the project database/backend and retry. A confirmed expired/revoked session leads to sign-in; a service outage remains retryable. For CSRF feedback, use one hostname, retain browser cookies, and sign in again if the bound session check cannot be restored. Do not work around this by placing tokens in storage or disabling the backend checks.

Local email tokens expire and are single-use. Request a new eligible message if a captured token is expired or superseded. Respect rate-limit responses rather than repeatedly submitting a credential. A successful status or role mutation can intentionally invalidate an account's current session.

The current scope does not include real lending, draft applications, contact/email editing, production deployment, a full screen-reader/accessibility audit, all-browser execution or performance targets. Public component examples demonstrate controls without changing business data. [The API inventory](../api/endpoints.md), [authentication guide](../authentication/phase-3-authentication.md) and [current verification record](../testing/phase-4-verification.md) separate implemented interfaces from future phases.
