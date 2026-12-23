# Phase 4 verification: frontend design system and account portal

Verified **2 December 2026, Asia/Calcutta**, on Windows with the existing Python 3.13.12, Node 24 and PostgreSQL 18.6 setup. This phase implements the account interface and design system. Loan management begins in Phase 5; no loan application or decision result is fabricated by the portal.

## Executed gate and artifacts

From PowerShell in `D:/Automated Loan Decisioning QA Framework`, with the project PostgreSQL cluster running:

```powershell
& './scripts/verify-phase4.ps1'
```

The complete verifier returned **exit code 0**. Its final suites passed without skips, errors or warnings:

| Check | Actual result | Local evidence |
| --- | --- | --- |
| Backend regression | **95 passed**: 37 authentication cases, 24 security/configuration cases, 6 mailbox cases, 1 committed concurrency case and 27 existing health/setup/guard cases. | [HTML](../../backend/reports/phase4-backend.html), [JUnit](../../backend/reports/phase4-backend.xml) |
| Independent PostgreSQL | **26 passed** using real PostgreSQL and rollback fixtures. | [HTML](../../qa/reports/phase4-database.html), [JUnit](../../qa/reports/phase4-database.xml) |
| Independent live HTTP | **9 passed**, including refresh concurrency, replay and forwarded-header checks. | [HTML](../../qa/reports/phase4-auth-http.html), [JUnit](../../qa/reports/phase4-auth-http.xml) |
| Independent Edge browser | **20 passed**: 13 portal cases, 5 session/error cases and 2 live connection smoke cases. | [HTML](../../qa/reports/phase4-browser.html), [JUnit](../../qa/reports/phase4-browser.xml) |
| Frontend | Strict TypeScript checking and Vite production build passed. Installed dependency graph matched the pinned packages. | `npm run build`, `npm ls --depth=0`; package/lock files. |
| Python static/dependencies | Backend Ruff lint/format and strict MyPy passed 35 source files; both environments passed pip consistency. Additional QA/helper Ruff checks passed. | Verifier and additional terminal output. |
| Database | Both databases stayed at **0002_authentication (head)**; both drift checks found no new operations. | Verifier output; [migration history](../database/migration-history.md). |

**150 distinct executed cases** in this phase's full gate. Repeated development runs are not added again. A final non-interactive heading-focus style adjustment received another build and public/keyboard/mobile checks, followed by the complete 20-case browser suite. No backend/schema changes followed their successful regression checks.

Reports, screenshots and generated JSON are ignored local artifacts. Their links work in the verified workspace or after rerunning the relevant checks; a clean checkout does not contain pre-generated reports. Partial browser runs use `phase4-browser-targeted.*` so they cannot replace the complete suite's reports. Failed runs are retained with their run IDs.

## Implemented and exercised behavior

The frontend now has 13 named routes plus a not-found fallback. Shared buttons, fields, password visibility controls, alerts, cards, badges, loading/empty states and page headings are used by registration, sign-in, verification, recovery, profile, security and administration. Public component examples and live system status are also available. The overview shows actual account details and an explicit unavailable application feature, rather than invented loan statistics.

Browser journeys exercised:

- Valid registration, captured email verification, sign-in, persisted profile changes, password changes, sign-out and protected-route redirects.
- Invalid email/password/required inputs and confirmation mismatch blocked before registration reaches the API; six invalid login attempts produce safe rate-limit feedback using the exposed `Retry-After` value.
- Forgot/reset password through private local mail, rejection of old credentials and successful sign-in with the replacement password.
- Safe internal return destinations and rejection of an external `next` target; an applicant cannot enter administrator controls.
- Administrator deactivation/reactivation and role changes revoke the target session. The resulting QA Engineer account sees a read-only profile because its role lacks profile-edit permission.
- Mobile navigation at **360 px and 390 px**, Escape dismissal, focus restoration, route selection and absence of document horizontal overflow. Desktop journeys use **1280 × 900**; public screenshots also cover the responsive layout. The skip link moves keyboard focus into main content.
- Missing access-cookie recovery through a valid refresh cookie; access/refresh cookies remain HttpOnly and local/session storage stay empty.
- Wrong current-password feedback keeps the session active; the correct current password then changes the password and revokes the session.
- A profile PATCH that commits but loses its response creates exactly one persisted audit effect and is not automatically replayed.
- Two tabs lose access simultaneously, share one successful refresh and remain authenticated without triggering replay revocation.
- A delayed profile response from account A cannot restore A after another client changes shared cookies to account B. Query cache, keyed workspace and the identity guard keep the new account's data visible.
- An in-page session-service outage preserves known in-memory identity and offers retry. After a full document reload, identity is unknown until checked; the unavailable state still offers retry instead of confirming logout. Recovery succeeds with the existing cookies and does not attempt refresh for a 503.

Each fixture checks for unhandled browser application errors. These cases do not constitute an exhaustive screen-reader, accessibility, security or cross-browser assessment.

## Integration changes and isolation

Two small backend changes support the interface. Missing refresh credentials now return 401 before creating a shared rate bucket for an empty credential; the new backend case repeats anonymous refresh requests and verifies no such bucket appears. CORS exposes `Retry-After` to the declared frontend origins so cross-origin browser requests can show accurate waiting guidance. Credential-bearing refresh limits and replay revocation remain active.

The browser wrapper refuses occupied ports **5173/8001**, starts its own Vite/test-API processes, validates API environment/readiness and stops only those processes. It uses the test runtime SQL role and a temporary JWT/HMAC scope for each run. Development keys are preserved. The QA environment imports no backend application modules; the browser interacts with the real HTTP service and PostgreSQL.

Generated accounts use unique synthetic addresses. Cleanup rechecks the database/server/API identity and deletes only those accounts, their role links, session/token/notification children, related audit rows and addressed mail captures. The administrator test promotes only its own generated fixture through the guarded test owner. It does not provision a standing administrator. Rate counters and anonymous redacted audit metadata intentionally remain in test. Both databases were checked after execution for zero user accounts, session families, refresh/account tokens and notifications; catalog rows remain intact.

## Visual, contrast and sensitive-data checks

Actual public-page captures were visually reviewed: [desktop sign-in](../../qa/reports/phase4-sign-in.png), [component gallery](../../qa/reports/phase4-components.png) and [mobile sign-in](../../qa/reports/phase4-mobile.png). Captures occur before credentials are entered. The navy navigation, form spacing, wrapping and color blocks were inspected; a misplaced heading outline and missing swatch dimensions were corrected.

Selected source-color pairs were calculated using relative luminance. [The JSON record](../../qa/reports/phase4-contrast.json) includes the stylesheet hash and method. Results: body/canvas **13.67:1**, secondary text/white **5.67:1**, primary button **5.37:1**, navigation **10.26:1**, input boundary/white **3.25:1** and focus/white **5.37:1**. These are bounded pair measurements, not a claim of full WCAG conformance or every rendered/disabled/hover state. Input boundaries were strengthened; decorative card borders remain light.

Configured private key/URL values, known synthetic test passwords and JWT-shaped strings were checked against Phase 4 HTML/XML/log/JSON artifacts without displaying their values. The check found no matches. This scan is bounded; it cannot prove the absence of every secret representation. No filled-credential screenshots or traces are exported. Local simulated mail deliberately contains private account tokens and stays ignored.

## Failures retained and corrected

The first 13-case run recorded **8 passed, 3 failed and 2 fixture errors**. The mobile drawer attempted to restore focus while its background was still inert; focus now returns after the state is committed. Two expectations were corrected for an allowed post-login return route and the actual permission-denial copy. A session-scoped synchronous Playwright fixture conflicted with the smoke fixture's own API context; module scope now tears it down before the next suite starts.

A later focused five-case run had **3 passed/2 failed**: the browser could not read the rate-limit header until CORS exposed it, and a reentrant routing callback attempted to fulfill an already handled request. The callback now clears/rechecks its pending queue and cleans up listeners/routes. An intermediate complete run had **19 browser passes/1 failure** because an outage test incorrectly assumed in-memory identity survives a document reload. It now separately checks in-page preservation and a fresh unavailable session check. Earlier failure HTML/JUnit files remain under `qa/reports/phase4-browser-failed-*.{html,xml}`; no failed run is presented as a pass.

## Remaining scope and next phase

The RTM has **84 rows: 26 PARTIAL, 58 PLANNED/NOT_RUN**. FR-UI-001/002 and NFR-007/009 now have scoped evidence; authentication/privacy/testability/reproducibility evidence also links here. Broader loan/staff pages, contact editing, full coverage targets and CI still prevent whole-requirement acceptance. The complete business Page Object framework remains a later phase; Phase 4 uses a small independent account-page adapter.

Only installed Edge was executed. Firefox/Safari/other browsers, Web Locks fallback across simultaneous unsupported tabs, screen readers, complete accessibility audit, production deployment, CI/Linux, load and coverage percentages remain unverified. Without Web Locks the queue coordinates only one tab; simultaneous tabs can safely trigger backend replay revocation and require sign-in. Optional administrator bootstrap creation was not executed. No schema revision or downgrade rehearsal was needed in Phase 4.

Owned API/frontend processes and the project database are stopped at handoff, preserving keys, catalog and schema. Start setup before rerunning the verifier. Next is **Phase 5: loan management**. See the [frontend guide](../frontend/phase-4-design-system.md) for exact setup/run commands, component contracts, route access and troubleshooting.
