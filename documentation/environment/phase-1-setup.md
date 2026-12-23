# Phase 1: Windows setup and connected foundation

> **Phase 1 historical evidence.** Phase 2 has since added the initial schema and separated migration/runtime ownership. Current setup also adds the two maintenance/test-runtime connection variables without rotating earlier credentials. Follow [Phase 2](../database/phase-2-database.md) for migrations/seeds and [project state](../../PROJECT_STATE.md) for current progress. The observed Phase 1 counts below remain that phase's recorded results.

Updated 30 November 2026, Asia/Calcutta. This guide covers the **application foundation**, not completed loan processing. Phase 0 was reviewed through the user's instruction to continue. Phase 2 requires the Phase 1 checks below or an explicit documented exception. Read [PROJECT_STATE.md](../../PROJECT_STATE.md) for the latest execution evidence.

## Objective, prerequisites, and concepts

Establish reproducible Python/React environments, an isolated real PostgreSQL instance, a minimal API, a frontend that checks that API, and an independent smoke suite. Prerequisites are the reviewed [requirements](../planning/01-requirements.md), Windows/PowerShell access, disk space and internet for first-time locked installs. A virtual environment isolates Python packages; a lock file records exact packages/hashes; a port identifies a listening service; liveness checks the process while readiness checks its required database. A successful build does not prove runtime connectivity.

The application still uses the [planned modular-monolith architecture](../planning/05-architecture.md). React calls the FastAPI health/version contracts; readiness executes PostgreSQL `SELECT 1` through SQLAlchemy/psycopg. The independent `qa/` environment calls HTTP URLs without importing backend source. No business tables, migrations, accounts, JWT/session module, loan forms, decisions, graph, or ML have been implemented in this phase.

## Verified inventory and installation sources

These are observed tools selected for this baseline, not claims that they are the newest versions available. Existing tools were reused instead of reinstalling them. Verify compatibility again before changing the selected Python/Node families or regenerating locks.

| Item | Observed baseline / decision | Official installation source if missing |
| --- | --- | --- |
| Windows/hardware | Windows 11 build 26300; 64-bit; 16 logical processors; reported 16 GB RAM (16,849,256,448 bytes); approximately 62.2 GiB free on D: at inventory time. | Inventory again if storage/resources change. |
| Python | 3.13.12 at `D:\Anaconda\python.exe`; this interpreter works. A separate Python 3.12 Store/launcher path was inaccessible. Project environments use the working 3.13 interpreter. | [Python Windows downloads](https://www.python.org/downloads/windows/). Select the compatible 3.13 family for this baseline; verify/retest a different patch. |
| Node/npm | Node 24.17.0, npm 11.13.0; frontend engines select Node `>=24 <25`. | [Node downloads](https://nodejs.org/en/download). Select the compatible 24 family, rather than assuming the site's default major matches this project. |
| Git | 2.55.0.windows.3; local repository initialized on `main`; no remote configured. | [Git for Windows](https://git-scm.com/install/windows). |
| VS Code | 1.148.0; extension recommendations recorded, individual extensions not assumed installed. | [VS Code Windows setup](https://code.visualstudio.com/docs/setup/windows). |
| PostgreSQL | 18.6 binaries at `C:\Program Files\PostgreSQL\18\bin`; the project uses a separate cluster and does not reconfigure an existing service. | [PostgreSQL Windows installers](https://www.postgresql.org/download/windows/). The community page links the Windows installer provider. |
| Postman | Project-local Postman CLI 1.95.0 installed and its version verified; selected in `postman/package.json`. Desktop Postman is not claimed installed. | [Postman downloads](https://www.postman.com/downloads/). Desktop app and CLI are separate options. |
| Docker / Neo4j | Deferred; neither is necessary for this native foundation. Docker follows native verification; Neo4j follows the verified core. | Installation instructions belong to their later phase, before use. |
| GitHub | Remote destination/account connection pending; no repository, remote, commit or push is claimed created remotely. | Configure the user's chosen account/repository when its destination is known. |

Open PowerShell in VS Code or Windows Terminal. Commands below assume this working directory unless a block explicitly changes it:

```powershell
Set-Location -LiteralPath 'D:\Automated Loan Decisioning QA Framework'
python --version
Get-Command python | Select-Object Source
node --version
npm.cmd --version
git --version
code --version
& 'C:\Program Files\PostgreSQL\18\bin\postgres.exe' --version
```

`Set-Location` selects the quoted path containing spaces. Version commands report the executable actually used; `Get-Command` exposes an unexpected Store alias/interpreter. `npm.cmd` selects the Windows command shim without depending on PowerShell's script execution policy. These commands inspect tools and do not install or upgrade them. On a fresh machine, install missing prerequisites from the official links, reopen the terminal, and repeat verification before project setup.

## Folders and installed dependencies

The existing workspace is retained. On a new machine, the equivalent PowerShell folder creation is `New-Item -ItemType Directory -Path 'D:\Automated Loan Decisioning QA Framework' -Force`; it creates/reuses the folder without deleting its contents. Obtain this project's tracked files before running setup; an empty directory alone does not contain the scripts or locks. Do not run a second Vite generator over the existing `frontend/`.

```text
backend/          FastAPI app, configuration, DB probe, tests, input pins and hash locks
frontend/         React/TypeScript/Vite app, package.json and package-lock.json
qa/               independent environment, HTTP smoke cases and its own hash lock
postman/          installed local Postman CLI dependency and npm lock
scripts/          setup, PostgreSQL bootstrap, start/stop and verification helpers
.vscode/          recommended editor extensions
documentation/    phase guides, reviewed requirements, architecture and RTM
.env              generated local configuration; ignored, contains credentials
.local/           private project cluster, credentials, caches and logs; ignored
```

| Dependency group | Exact selected direct pins | Why installed now |
| --- | --- | --- |
| Backend HTTP/settings | FastAPI 0.165.0; Uvicorn 0.55.0; Pydantic 2.14.4; pydantic-settings 2.16.3. | Serve API/OpenAPI and validate configuration without revealing secrets. |
| Backend persistence | SQLAlchemy 2.1.9; psycopg[binary] 3.3.9; Alembic 1.20.1. | Real PostgreSQL connections; Alembic is available for Phase 2, with no migration yet. |
| Backend development | HTTPX 0.29.0; Pytest 9.2.0; pytest-html 4.2.0; Ruff 0.17.6; MyPy 2.4.1; pip-tools 7.7.0. | ASGI contract tests/reports, formatting/lint/types and lock generation. Tests use direct HTTPX transport to avoid the current Starlette TestClient adapter's deprecated HTTPX path. |
| Independent QA | HTTPX 0.29.0; psycopg[binary] 3.3.9; Pytest 9.2.0; pytest-html 4.2.0; Playwright 1.65.2. | External HTTP/SQL checks and the browser foundation; installed Playwright does not imply browser binaries or UI scenarios have run. |
| Frontend runtime | React/React DOM 19.3.1; TanStack Query 5.108.4; Axios 1.21.1; Lucide React 1.83.0. | Components, explicit server/loading/error state, credentialed API client and icons. |
| Frontend development | TypeScript 7.0.2; Vite 8.4.0; React plugin 6.3.0; @types/node 24.19.4; @types/react 19.3.3; @types/react-dom 19.3.0. | Type checking, local build/server and matching development typings. |

Direct pins live in `backend/requirements.in`, `backend/requirements-dev.in`, `qa/requirements.in`, and npm package manifests. Generated `.txt` Python locks include transitive packages and hashes; backend production/dev dependencies are separate. `package-lock.json` records npm resolution. Hash-checked installation verifies downloaded artifacts against those locks; it is not a security audit. This lock/install combination has been exercised on Windows/Python 3.13; Linux CI compatibility is not established yet. Later modules add justified dependencies only when needed.

## Create environments and configure isolated PostgreSQL

Use explicit Python paths when interpreter resolution is uncertain. The following creates only missing environments and does not require activation:

```powershell
if (-not (Test-Path -LiteralPath '.\backend\.venv\Scripts\python.exe')) {
    & 'D:\Anaconda\python.exe' -m venv '.\backend\.venv'
}
if (-not (Test-Path -LiteralPath '.\qa\.venv\Scripts\python.exe')) {
    & 'D:\Anaconda\python.exe' -m venv '.\qa\.venv'
}
& '.\scripts\setup-local.ps1' -PythonExe 'D:\Anaconda\python.exe' -InstallDependencies
```

`-m venv` creates isolated package directories. Setup's `-PythonExe` defaults to `python`; the explicit path above selects the verified interpreter. Before creating environments or installing anything, setup checks that this executable and both existing virtual environments use **64-bit Python 3.13**. Wrong-version or incomplete environments are preserved and rejected, never silently deleted/recreated. `-InstallDependencies` installs the backend/QA hash locks, runs `npm ci` for both frontend and the project-local Postman CLI, then invokes `bootstrap_local.py` with the backend interpreter. Running setup without `-InstallDependencies` reuses installed packages and checks/starts the project database. An alternative PostgreSQL binary location is passed with `-PostgresBin 'C:\Your\PostgreSQL\bin'`. Every subprocess failure stops setup; read the first failure before retrying.

The bootstrap generates random owner/app/test passwords, initializes `.local/postgres-data`, binds PostgreSQL to `127.0.0.1:55432`, and creates `loanquality_dev`/`loanquality_test` with separate non-superuser roles. Each retry reconciles the managed `loanquality-local.conf` include, including after initialization was interrupted before configuration. It verifies the server's data directory belongs to this project before changing roles/databases. It revokes public connection rights, grants each role its intended database, and confirms each role is denied the other database. Existing project credentials/data are reused. It never deletes a cluster; an incomplete nonempty cluster requires inspection. This is actual PostgreSQL, not SQLite. No business tables or Alembic revision are created; database migration version remains **none**.

The generated `.env` contains `APP_NAME`, `APP_VERSION`, `APP_ENV=development`, `DATABASE_URL` using `postgresql+psycopg`, a separate `TEST_DATABASE_URL`, and JSON `ALLOWED_ORIGINS=["http://127.0.0.1:5173","http://localhost:5173"]`. Backend settings read the root file regardless of terminal directory; the QA suite uses URL/environment configuration independently. Bootstrap rejects effective database URL settings that do not match the expected local host/port, role, database, driver and generated credential, including process-environment overrides. **Do not copy `.env.example` over `.env` or display generated passwords/connection URLs.** The example documents names; bootstrap creates usable secrets. If `.env` exists without matching `.local` credentials, setup stops to preserve it rather than guessing.

## Run and inspect the foundation

Keep the database running after setup. In two separate PowerShell terminals, each at the project root, start the long-running services:

```powershell
& '.\scripts\start-backend.ps1'
```

```powershell
& '.\scripts\start-frontend.ps1'
```

The backend starts the `app.main:create_app` Uvicorn factory on `127.0.0.1:8000`, with raw access logging disabled in favor of allowlisted structured logs. The frontend starts Vite on `127.0.0.1:5173` with strict port selection. Its API client uses the Vite configuration/optional `VITE_API_BASE_URL`; no database password belongs in a `VITE_` variable because frontend values reach browsers. Stop each foreground process with Ctrl+C. To stop only this project's PostgreSQL cluster, run `& '.\scripts\stop-local-database.ps1'`; it disconnects current project sessions without deleting files or touching an unrelated installed cluster.

Manual verification:

```powershell
Invoke-RestMethod 'http://127.0.0.1:8000/health/live' | ConvertTo-Json -Depth 4
Invoke-RestMethod 'http://127.0.0.1:8000/health/ready' | ConvertTo-Json -Depth 4
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/system/version' | ConvertTo-Json -Depth 4
```

Expected contracts, not fabricated runtime output: live returns 200 with `data.status="alive"`; ready returns 200 with `data.status="ready", database="connected"` only after a real SQL query, or 503 with safe error code `DATABASE_UNAVAILABLE`; version returns minimal name/version/environment. Responses include `request_id` and `X-Request-ID`; no connection URL/stack trace appears. Open [API docs](http://127.0.0.1:8000/api/v1/docs) and [frontend](http://127.0.0.1:5173), then click **Check connection**. Confirm the badge reflects real responses; stopping PostgreSQL must not leave a falsely connected badge after a fresh check. Restart with setup, then check again. These links work only while the local servers run.

## Automated verification and observed evidence

After starting the database/backend/frontend, run the combined verifier **once** from the project root:

```powershell
& '.\scripts\verify-phase1.ps1'
```

The script checks installed dependency consistency with `pip check`, then runs backend Pytest, Ruff lint/format and strict MyPy, the frontend production build, and independent QA. It stops at a failing command and reports its layer; inspect that error before retrying. Pytest covers health/config/CORS/correlation/redaction and safe bootstrap recovery, emits HTML/JUnit artifacts, and exits nonzero on failure. Backend database probes are injected for those unit cases; they do not substitute for the independent real PostgreSQL readiness check. Ruff checks without silently editing; MyPy uses the Pydantic plugin. Independent QA calls `API_BASE_URL` (default `http://127.0.0.1:8000`) and exercises the UI. `npm run build` type-checks and creates assets without deploying them. Per-user test caches under `.local/pytest-cache/<Windows username>/` avoid cache-ACL contention between interactive and agent processes. Use the exact component commands in the verifier for targeted diagnosis; already green checks need not be repeated without a relevant change.

Observed evidence: **18 backend tests passed without warnings**: 14 health/configuration cases and four isolated setup-safety cases. Ruff lint/format and strict MyPy passed across nine Python files; frontend production build passed. **Five independent QA checks passed**: three HTTP checks, including real PostgreSQL readiness, and two headless checks using the existing Microsoft Edge installation for connected UI and a simulated readiness error. A read-only real PostgreSQL timeout diagnostic confirmed `statement_timeout=3s`; `SELECT pg_sleep(5)` was cancelled with SQLSTATE `57014` after approximately 3.008 seconds. This demonstrates the configured server statement limit, not a universal request deadline. HTML/JUnit evidence is in `backend/reports/phase1.html`, `backend/reports/junit.xml`, `qa/reports/phase1.html` and `qa/reports/junit.xml`. Local Postman CLI 1.95.0 is installed and verified. These recorded runs do not imply services stay running across sessions; start them again when needed. No coverage/load-performance/security-scan result is claimed. PROJECT_STATE.md records the latest verification date and any changes after these runs.

The current Windows browser smoke defaults to installed Microsoft Edge (`BROWSER_CHANNEL=msedge`). If Edge is unavailable, `& '.\qa\.venv\Scripts\python.exe' -m playwright install chromium` downloads the matching Chromium binary; set `$env:BROWSER_CHANNEL = 'chromium'` before running QA to select it. Browser installation is a download step, not a test; the recorded two UI checks used Edge. Cross-browser/POM suites remain later work. Postman uses a project-local install: from `postman/`, `npm.cmd ci` replays its generated npm lock, and `.\node_modules\.bin\postman.cmd --version` verifies the CLI. This is not a verified Desktop app or an executed collection/Newman suite.

## Files created and how to verify them

All paths are project-relative; these are **Create** actions for this phase. Complete implementations are in the files rather than repeated here. Dependencies and purposes are listed so a future edit has a clear boundary.

| Exact file(s) | Purpose / dependencies | Verification |
| --- | --- | --- |
| `backend/app/__init__.py`, `backend/app/core/__init__.py`, `backend/app/db/__init__.py` | Python package boundaries. | Imports succeed in the backend environment. |
| `backend/app/core/config.py` | Pydantic Settings; secret URL, environment and explicit origin validation. | Missing/bad URL and unsafe-origin cases pass; settings never print credentials. |
| `backend/app/core/logging.py` | Standard-library JSON logger with safe field allowlist. | Redaction test excludes query/exception secrets. |
| `backend/app/db/session.py` | SQLAlchemy/psycopg, pool size three, three-second connect/pool limits, server statement_timeout 3000 ms and `SELECT 1`. Limits apply separately, not as one total request deadline. | Real readiness check reaches PostgreSQL; outage returns safe 503. |
| `backend/app/main.py` | FastAPI factory, middleware, CORS, health/version and docs. | Backend cases and live API docs/HTTP checks. |
| `backend/tests/test_health.py`, `backend/tests/test_setup_safety.py`, `backend/pyproject.toml` | Health/configuration and isolated bootstrap-recovery/identity tests plus Ruff/MyPy configuration. | Eighteen tests and static checks passed; bootstrap fixtures use temporary directories, not the real cluster. |
| `backend/requirements.in`, `backend/requirements-dev.in`, `backend/requirements.txt`, `backend/requirements-dev.txt` | Direct pins, production/dev separation and generated hash locks. | Hash-checked installation in the selected Python environment. |
| `qa/requirements.in`, `qa/requirements.txt`, `qa/pytest.ini`, `qa/conftest.py`, `qa/tests/smoke/test_foundation.py`, `qa/tests/smoke/test_frontend.py` | Independent dependency/config/client/test boundary. | Three HTTP and two browser smoke tests; no backend imports. |
| `frontend/package.json`, `frontend/package-lock.json`, `frontend/tsconfig.json`, `frontend/vite.config.ts`, `frontend/index.html` | Pinned npm project, TypeScript/Vite and HTML entry. | `npm ci` and production build. |
| `frontend/src/main.tsx`, `frontend/src/App.tsx`, `frontend/src/styles.css`, `frontend/src/services/api.ts` | React/Query/Axios UI and typed API client. | Real connection badge, loading/error/retry states; browser review. |
| `scripts/setup-local.ps1`, `scripts/bootstrap_local.py`, `scripts/start-backend.ps1`, `scripts/start-frontend.ps1`, `scripts/stop-local-database.ps1`, `scripts/verify-phase1.ps1` | Interpreter-checked local setup, targeted process lifecycle and combined verification. | Setup/start/stop/smoke; existing credentials/data preserved. |
| `.env.example`, `.gitignore`, `.vscode/extensions.json` | Configuration reference, local-secret exclusion and editor recommendations. | Check ignored paths and open recommended extensions in VS Code. |
| `postman/package.json`, `postman/package-lock.json` | Installed project-local CLI pin and npm lock. | CLI version 1.95.0 verified; desktop/collection execution are separate. |

VS Code recommends Python, Pylance, Ruff, Prettier and PowerShell extensions. Open its Extensions view and review/install the recommendations; extension installation is not inferred from the JSON file. Select `backend/.venv/Scripts/python.exe` for application work and `qa/.venv/Scripts/python.exe` for independent tests. Avoid a shared global interpreter selection that silently runs tests against the wrong packages.

## Troubleshooting, security, performance, and rollback

| Symptom | Diagnosis and correction |
| --- | --- |
| Python opens Store or points to the wrong version | Run `Get-Command python`; pass `-PythonExe 'D:\Anaconda\python.exe'` to setup. It requires 64-bit 3.13 and validates existing backend/QA environments. If an environment is rejected, inspect its interpreter and preserve its files before deciding how to replace it. Do not assume an installed Store launcher is executable. |
| Script/activation blocked | Inspect `Get-ExecutionPolicy -List`; explicit `.venv\Scripts\python.exe` needs no activation. If organizational policy permits, launch only the reviewed script in a new process with `powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\scripts\setup-local.ps1' -PythonExe 'D:\Anaconda\python.exe' -InstallDependencies`; do not change machine-wide policy. |
| PostgreSQL initdb fails under a restricted process token | Confirm the working directory/binary path and complete error. Run the same setup script in the user's ordinary PowerShell terminal if this agent sandbox cannot initialize the Windows process. Do not disable database authentication or delete an existing cluster. |
| 55432/8000/5173 already occupied | Inspect `Get-NetTCPConnection -LocalPort 55432,8000,5173 -State Listen -ErrorAction SilentlyContinue`; identify ownership before stopping anything. The script avoids existing PostgreSQL service ports; Vite refuses silent port changes. |
| Readiness 503 | Confirm project cluster startup, configured port and app-role/database match without printing the URL. Liveness may still be 200; that difference is intentional. Retry setup/start, inspect sanitized logs, then repeat readiness. |
| Browser CORS/network error | Use the configured 127.0.0.1/localhost origin and port5173; confirm backend start and Vite proxy/API base. `ALLOWED_ORIGINS` is a JSON array of exact origins, without wildcard, credentials, paths or trailing slash. |
| HTTP404 | Check `/health/live`, `/health/ready`, `/api/v1/system/version` or `/api/v1/docs`; business endpoints are not available yet. |
| pip/npm installation or hash mismatch | Check interpreter/Node family and exact failure. Preserve the lock; do not remove hash checking or use force/legacy peer-dependency flags to hide incompatibility. Regenerate reviewed locks only after a deliberate dependency change. |
| Git dubious ownership | In this sandbox use the per-command safe-directory flag below; do not globally trust every repository or change filesystem ownership. |
| Existing .env but no matching local credentials | Preserve both configuration/data; establish which database it targets before rerunning bootstrap. Do not overwrite passwords or delete the database as a first fix. |

Security: generated secrets stay in ignored `.env`/`.local`; keep their filesystem access limited to the local user and never publish or paste them. Runtime roles are non-superusers, dev/test databases are separate, and the project cluster listens only on loopback. No JWT secret is fabricated before authentication exists. Minimal version metadata is public only in this development/test foundation; detailed infrastructure is not exposed. Performance: small connection/resource settings suit this laptop. Connection establishment, pool acquisition and server-side statement execution have separate three-second limits; their total and network delivery are not an absolute three-second readiness deadline. No load, availability or production-scale claim follows from these smoke tests. Rollback: stop this project's foreground services and project cluster, preserve configuration/data, then revert only reviewed tracked code/dependency changes. No destructive reset command is required.

## Git/GitHub handoff and phase acceptance

From the project root, inspect local changes using the repository-specific trust exception:

```powershell
git -c 'safe.directory=D:/Automated Loan Decisioning QA Framework' status --short
git -c 'safe.directory=D:/Automated Loan Decisioning QA Framework' check-ignore .env .local/postgres-credentials.json
git -c 'safe.directory=D:/Automated Loan Decisioning QA Framework' diff --stat
```

`status`/`diff` inspect changes; `check-ignore` must identify private paths as ignored. After reviewing tracked files and configuring the user's own Git identity if needed, future local commands are `git -c 'safe.directory=D:/Automated Loan Decisioning QA Framework' add .gitignore .env.example .vscode README.md PROJECT_STATE.md CHANGELOG.md backend frontend qa postman scripts documentation` and `git -c 'safe.directory=D:/Automated Loan Decisioning QA Framework' commit -m 'feat: add verified local application foundation'`. Inspect `diff --cached --stat` and staged content first. Do not stage credentials, `.venv`, node_modules, local database or private reports. A commit is not claimed performed here. GitHub requires the user's actual owner/repository destination and access; add/push the remote only after that destination is established, with no invented URL or unknown remote.

| Original Phase 1 item | Completion/verification condition |
| --- | --- |
| 1 Windows; 2 hardware | Inventory above recorded; repeat if machine changes. |
| 3 Python; 4 Node; 5 Git; 6 VS Code/extensions | Executables verified; editor extension installation reviewed separately. |
| 7 Docker; 9 Neo4j | Explicitly deferred until required; no placeholder service. |
| 8 PostgreSQL | Binaries verified; separate local cluster, roles, databases and real readiness must pass. |
| 10 Postman; 11 links; 12 versions | Official links/pins documented; local CLI 1.95.0 installed and verified. |
| 13 folder; 14 PowerShell creation | Existing root retained; safe creation command documented for fresh checkout. |
| 15 virtualenv; 16 backend; 17 frontend; 18 frontend dependencies | Separate environments, locked installs and production build checked. |
| 19 configuration; 20 Git; 21 GitHub | Generated ignored configuration; local main repository; remote destination pending. |
| 22 health; 23 React; 24 frontend/backend; 25 database | Correct HTTP contracts plus real connected UI/readiness proof required. |
| 26 smoke; 27 run commands; 28 expected behavior | Eighteen backend and five independent HTTP/Edge checks passed; retain their separate artifacts and rerun after relevant changes. |
| 29 troubleshooting; 30 checklist; 31 project state | This guide/checklist plus root's updated PROJECT_STATE.md. |

Definition of Done: reproducible locked setup, correctly scoped real PostgreSQL, running frontend/backend and documented API docs, green foundational tests/static/build/smoke checks with reports, reviewed connection/error behavior, protected secrets, and updated project state/limitations. GitHub still needs the user's owner/repository destination and connection; editor recommendations do not prove extensions installed. Record remaining checks or obtain an explicit documented exception before treating the complete Phase 1 gate as accepted. Planned results are not evidence.

- [ ] Review installed interpreter/tool versions and chosen compatible families.
- [ ] Reproduce locked environments and retain configuration without exposing credentials.
- [ ] Verify app/test isolation and real PostgreSQL connectivity.
- [ ] Review UI connected/error/retry states and request correlation.
- [ ] Inspect backend/static/build and independent runtime smoke artifacts.
- [x] Verify local Postman CLI 1.95.0.
- [ ] Review VS Code recommendations and pending GitHub destination separately.
- [ ] Update PROJECT_STATE.md, known limitations and acceptance evidence; start Phase 2 only after its gate is satisfied.

Interview preparation: **Why separate environments?** To prove QA does not rely on application imports or accidental packages. **Why two health routes?** A live process can have an unavailable dependency. **Why lock hashes?** To reproduce selected artifacts rather than silently resolve different dependencies. **Why no migration yet?** Connectivity is verified first; Phase 2 introduces reviewed schema changes. **Why can a green build coexist with a red UI badge?** Build checks compilation; live database/API requests prove runtime connectivity. **Why separate app/test roles?** To restrict accidental cross-environment access and keep cleanup away from development data.
