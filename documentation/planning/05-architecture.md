# Phase 0 architecture proposal

> **Historical planning baseline, 29 November 2026.** The user instructed continuation into Phase 1, whose local foundation was verified on 30 November. Statements/checklists below describe the original planning stage. Consult [current project state](../../PROJECT_STATE.md) and [scoped execution evidence](../testing/phase-1-verification.md) for implemented versus pending work; current implementation/verification progress is tracked in the RTM, without treating partial evidence as full acceptance.

Status: PLANNED, awaiting requirements review. Date: 2026-11-29 (Asia/Calcutta).

## Architectural decision

Build a modular monolith with a React/TypeScript browser client, one FastAPI application, PostgreSQL, private synthetic document storage, and mock integration adapters. Keep the QA project independently installable and runnable against configured URLs. A modular monolith is one deployed backend with separate business modules; it avoids operating several services before their boundaries are understood.

FastAPI supports grouping routes and dependencies into modules using `APIRouter`; that provides a suitable starting mechanism for this design. [Official FastAPI guidance](https://fastapi.tiangolo.com/tutorial/bigger-applications/).

The decisions below are our educational design, not a description of any company's internal architecture.

## System architecture

```mermaid
flowchart TB
    User[Applicant or authorized staff] --> UI[React TypeScript presentation]
    UI -->|HTTPS JSON and multipart| API[FastAPI versioned API]
    API --> Auth[Authentication and scoped authorization]
    Auth --> Services[Application services and transaction coordination]
    Services --> Domain[Loan lifecycle and financial calculations]
    Domain --> Decision[Versioned deterministic decision engine]
    Domain --> Pipeline[Fixed processing state machine]
    Pipeline --> KYC[Synthetic KYC adapter]
    Pipeline --> Fraud[Deterministic fraud indicators]
    Pipeline --> Risk[Rule based credit risk]
    KYC --> Mocks[Mock financial providers]
    Risk --> Mocks
    Services --> Repo[Repositories and SQLAlchemy unit of work]
    Repo --> PG[(PostgreSQL authoritative store)]
    Services --> Files[Private synthetic file storage]
    Services --> Mail[Local email simulation]
    API --> Logs[Redacted logs and correlation IDs]
    Services --> Audit[Append only audit events]
    Audit --> PG
    subgraph Later[Advanced release after core verification]
        Graph[(Neo4j projection)]
        Outbox[Outbox dispatcher and reconciliation]
        Workflow[Versioned visual workflow execution]
        ML[Advisory ML predictions]
    end
    PG -. committed events .-> Outbox
    Outbox -. eventual synchronization .-> Graph
    Fraud -. optional graph adapter .-> Graph
    Pipeline -. later .-> Workflow
    Risk -. later .-> ML
    subgraph IndependentQA[Independent QA project]
        Runner[Pytest fixtures and test suites]
        POM[Playwright page objects]
        Clients[HTTP API and SQL clients]
        Reports[JUnit HTML Allure evidence]
        Runner --> POM
        Runner --> Clients
        Runner --> Reports
    end
    POM -->|browser| UI
    Clients -->|HTTP| API
    Clients -->|isolated read validation| TestPG[(Test PostgreSQL)]
    CI[GitHub Actions quality gates] --> Runner
    CI -->|verified builds| Demo[Controlled demonstration deployment]
```

Solid components are core designs; dotted integrations belong to advanced releases. No component is implemented yet. In test environments the API uses Test PostgreSQL instead of the development database. QA never queries the development database by default.

## Responsibilities of the sixteen layers

| Layer | Responsibility and boundary |
| --- | --- |
| Presentation | Accessible forms, routes, loading/error states, draft editing, explanations. Client validation improves feedback; server validation decides validity. |
| API | `/api/v1` routing, typed input/output schemas, status codes, pagination and correlation headers. It calls services rather than writing SQL directly. |
| Authentication/authorization | Validate session, current account status, permissions, ownership and staff assignments on every protected operation. Deny by default. |
| Application services | Coordinate use cases such as submit, evaluate and review. Own transaction boundaries and idempotency. |
| Business logic | Explicit application transitions, product constraints and immutable input snapshots. No HTTP or database imports in pure calculation/rule modules. |
| Financial decision engine | Evaluate structured rules in a deterministic order; persist outcomes, matched rules, deciding rule, explanations and policy version. No `eval`. |
| Workflow execution | Core uses a fixed, coded state machine. Advanced workflow definitions compile into a validated acyclic graph; published versions remain immutable. |
| KYC integration | Validate synthetic files and call a replaceable mock verifier. Distinguish failed verification from provider unavailability. |
| Fraud detection | Identify synthetic duplicates/shared identifiers and route uncertainty to review. Advanced graph lookups enrich these signals. |
| Machine learning | Deferred advisory adapter with input/model versions and a failure fallback. It cannot silently replace mandatory rules. |
| Repository/data access | Parameterized queries, optimistic version checks, explicit writes and mapping to persistent models. |
| Relational storage | PostgreSQL transactions, constraints, indexes, version history, decisions and audit records. |
| Graph storage | Deferred Neo4j projection of synthetic relationships; never the authoritative financial transaction record. |
| Monitoring/audit | Minimal liveness/readiness, structured redacted logs, durable audit history and actor/request references. |
| Independent QA | Public-contract UI/API verification and explicit isolated database checks without importing application business logic. Backend unit tests remain in `backend/tests`. |
| CI/CD/deployment | Locked installs, migrations, tests, evidence, artifact builds and controlled releases. Deployment is a later phase. |

## Application execution flow

```mermaid
sequenceDiagram
    actor A as Applicant
    participant UI as React client
    participant API as FastAPI
    participant S as Application service
    participant DB as PostgreSQL
    participant M as Mock providers
    participant D as Decision engine
    A->>UI: Register, verify email, log in
    UI->>API: Create or update owned draft
    API->>S: Authenticate and validate
    S->>DB: Save draft and audit in a transaction
    A->>UI: Submit synthetic application
    UI->>API: Submit with idempotency key and version
    API->>S: Check owner, state, product and input
    S->>DB: Freeze versions and inputs; record submission
    S->>M: Run bounded simulated verification
    M-->>S: Verified result or typed failure
    S->>DB: Persist assessment and status checkpoint
    S->>D: Evaluate immutable inputs and policy
    D-->>S: Decision and rule trace, or review requirement
    S->>DB: Commit outcome, history, review task and audit
    API-->>UI: Current persisted status and explanation link
    UI-->>A: Timeline and permitted reasons
```

Submission and evaluation are bounded service calls. Database commits are short; do not keep database locks open during network calls. Technical interruption leaves a durable checkpoint and no fabricated final outcome. A retry reloads the checkpoint, verifies the expected version and repeats only operations whose effects are deduplicated. See the exact processing and API choices in [the domain design](02-domain-design.md).

If processing later becomes asynchronous, a database-backed job/outbox and supervised runner must be introduced before returning an asynchronous acceptance response. An in-memory background task alone does not provide durable delivery. Email delivery failure must not roll back a committed decision; store notification intent and retry it separately.

## Authentication flow and token strategy

1. Registration normalizes email, validates privacy consent and password confirmation, hashes the password using Argon2, and creates an expiring verification token stored only as a digest.
2. Verification consumes the token once. Login checks verification, active status and rate limits before issuing credentials.
3. Browser authentication uses a short-lived JWT access cookie and a rotating opaque refresh cookie. Both are HttpOnly, have narrowly scoped paths, and use Secure in HTTPS environments. No sensitive token is stored in browser localStorage. Loopback HTTP development requires a documented development-only cookie configuration.
4. Each authenticated request validates the JWT signature, allowed algorithm, issuer, audience, expiry, session identifier and user security version. The backend checks the current session/account record so logout, role changes and deactivation take effect without waiting for expiry.
5. Refresh uses a stored token digest, expiry, rotation and reuse detection; replay revokes the affected session family. Logout revokes the server-side session and clears both cookies.
6. Password reset uses a short-lived single-use digest token and a generic request response. Successful reset/change revokes existing sessions. Raw tokens and passwords never enter logs or QA artifacts.

Cookie-authenticated writes require an explicit CSRF mechanism plus origin validation; SameSite is only one protective layer. The planned mechanism is a session-bound CSRF token returned to the client and sent in a custom header, with strict allowed origins. Pre-login token issuance also protects login/registration. [OWASP CSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html).

Prefer serving frontend and API under the same site in the demonstration environment. Development uses an explicit origin allowlist and credentialed requests; never combine wildcard origins with credentials. Shared hosting choices and cross-site cookie implications must be verified before deployment.

## Data, failures and consistency

| Operation | Transaction and failure policy |
| --- | --- |
| Create/update draft | Validate writable fields; save draft plus audit; reject stale version without overwriting another update. |
| Submit | Enforce a scoped idempotency key, validate ownership/state, freeze input/product/policy snapshots, append state history and audit atomically. Concurrent duplicates produce one committed submission. |
| Provider call | Call outside database locks with finite timeout; retry only documented transient failures for idempotent operations. Save attempt identifiers and sanitized results. |
| Persist decision | Atomically append immutable decision, deciding rule/trace, status history, any review task and audit. A storage failure rolls back these effects together. |
| Manual resolution | Require assignment plus explicit override permission, reason, referenced decision and expected version. Append a new decision; retain previous decision. |
| Document upload | Validate extension, MIME, signature and 5 MB initial limit; stage private content, commit metadata, and clean up orphan staged files. Never serve arbitrary filesystem paths. |
| Graph synchronization | Advanced: commit an outbox event in the PostgreSQL transaction; acknowledge only after idempotent graph upsert. Retry/reconcile independently. No distributed atomic-transaction claim. |
| Audit failure | A required business audit failure aborts the associated database mutation. A request that cannot reach the database logs only a sanitized operational failure. |

Expected API failures use the domain error envelope. A provider timeout is a processing error or review requirement; it is never evidence of low creditworthiness. A database outage returns a controlled service error and an unknown commit result is resolved by the idempotency key before retrying. Logs include request ID, event, duration and sanitized code, not full applicant payloads.

For exact monetary storage the schema uses PostgreSQL `NUMERIC`, with precision and scale chosen explicitly. PostgreSQL documents `numeric` as an exact type appropriate for monetary amounts; binary floating-point types are inexact. [PostgreSQL numeric types](https://www.postgresql.org/docs/current/datatype-numeric.html). The application rounding contract is specified in the domain design rather than relying on database rounding defaults.

## Planned dependencies and why they exist

These are selections for review, not installed packages or a compatibility matrix. Verify stable releases, Python/Node engine support and conflicts in Phase 1 before selecting exact pins and creating lock files. Omit packages from the initial install until their feature is implemented.

| Area | Production dependencies and purpose | Development/test dependencies and purpose |
| --- | --- | --- |
| Frontend foundation | React/React DOM: components; TypeScript: checked contracts; React Router: route handling; Axios: one credentialed HTTP client; TanStack Query: server cache and request state. | Vite: development server/build; TypeScript compiler: type checks; ESLint: code checks; Prettier: formatting. |
| Forms and UI | React Hook Form: form state; Zod: client validation; resolver adapter: connect form/schema; Tailwind CSS: styling; Lucide React: icons; Sonner: notifications. Add Recharts when charts are built. | Vitest and React Testing Library: component behavior; jsdom: DOM test environment. Add Tailwind's verified build integration according to its installed version. |
| Backend HTTP/config | FastAPI: API and OpenAPI; Uvicorn: ASGI runtime; Pydantic: input/output validation; Pydantic Settings: environment configuration. | Ruff: formatting/lint; MyPy: type checking; Pytest and pytest-cov: unit/integration testing and coverage. |
| Persistence/security | SQLAlchemy: database access; Alembic: schema migrations; psycopg: PostgreSQL driver; PyJWT: JWT validation; argon2-cffi: password hashing. | Isolated PostgreSQL service for genuine integration tests. SQLite may be used only for narrow tests that do not depend on PostgreSQL behavior. |
| Integrations | HTTPX: provider requests; Tenacity: bounded eligible retries. Use standard-library logging and Decimal; no extra dependency for those. | HTTPX and replaceable adapters: test HTTP behavior without live financial providers. |
| Independent QA | Separate environment; no runtime dependency from the application on QA. | Pytest, Playwright and pytest-playwright: runner/browser integration; pytest-xdist: isolated parallel workers; HTTPX: API client; psycopg: SQL validation; Faker: synthetic factories; Hypothesis: boundary/property exploration; jsonschema: contract validation; pytest-html, allure-pytest and pytest-cov: reporting/coverage. JUnit is supplied by Pytest. |
| API artifacts | OpenAPI is generated by FastAPI; no separate server dependency. | Postman collections and Newman: independent request suites. Verify the matching reporter packages before installing. |

Factory Boy and DeepDiff can be added when custom factories or structured assertions prove insufficient. A second HTTP client is unnecessary. Allure's report-rendering CLI and its runtime prerequisites must be verified separately from its Pytest adapter. Browser binaries are installed explicitly for the locked Playwright release.

Locust is introduced for a small controlled 20-user baseline once the core application is stable; it is not required for initial scaffolding. Deferred advanced dependencies: React Flow for the workflow editor; the Neo4j driver for graph adapters; NumPy, Pandas, scikit-learn and Joblib for the baseline ML pipeline; XGBoost, Matplotlib, Seaborn and SHAP for evaluated model comparisons/explanations. Schemathesis, Pact, mutation tools, observability tools and Redis are introduced only for a justified advanced work package. No package in this paragraph is an implemented feature.

## Deployment and scaling proposal

Core local services: frontend, backend, PostgreSQL and Mailpit or an equivalent email simulator. Private files remain outside the public asset tree. Docker Compose is introduced after native connectivity works, with a separate isolated test configuration and QA runner. Neo4j and its dispatcher are an advanced profile, so they do not consume RAM for core development.

Demonstration topology: HTTPS edge serves static frontend and routes `/api` to the backend; backend alone reaches the private database, document storage and email service. Do not expose database ports or private reports publicly. Pin container images, use least privilege and health checks, run migrations once per release, smoke-test the released version, and preserve a previous image plus tested recovery procedure. No hosting provider or paid account is chosen yet.

Begin with one backend process and measured database connection limits on the reported 16 GB laptop. Any in-process rate limiter is limited to a single-process demonstration; scaling requires a shared limiter before enabling additional processes. Scaling the API also requires shared file storage and durable work coordination. Cache only measured bottlenecks, and never cache authorization in a way that hides account revocation.

## Isolation and folder boundaries

Create folders progressively; only documentation and its verifier exist in Phase 0. The intended structure retains the supplied prompt's `documentation/` root.

```text
frontend/src/                 presentation, routes, forms, API client, UI tests
backend/app/api/v1/           versioned routers and authorization dependencies
backend/app/core/             settings, security, logging and domain exceptions
backend/app/models/           SQLAlchemy persistence models
backend/app/schemas/          HTTP/provider schemas
backend/app/repositories/     data access
backend/app/services/         auth, loans, financial, kyc, risk, fraud, decisioning, reviews
backend/app/integrations/     interfaces and deterministic mocks
backend/tests/                source-level unit/integration tests
backend/migrations/           reviewed Alembic revisions
qa/                          own dependencies, config, clients, POM, fixtures, suites and reports
postman/                     collections and non-secret environment templates
databases/                   reviewed validation queries and synthetic seed definitions
documentation/               requirements, diagrams, testing, API and phase guides
scripts/                     PowerShell setup, start and verification commands
.github/workflows/           CI and release pipelines, added in their phase
machine_learning/            deferred data cards, training, evaluation and model tests
performance/ and security/   deferred controlled test configurations and evidence
monitoring/                  optional observability configurations
```

The QA runner may install from its own lock file and receive only the deployed base URLs, test account configuration, OpenAPI artifact and authorized isolated database connection. It must not import `backend.app` to compute expected business outcomes. Page objects wrap browser interactions and centralize selectors, as described in [Playwright's Python POM documentation](https://playwright.dev/python/docs/pom). Independent expected financial values are prepared outside the production calculation implementation.
