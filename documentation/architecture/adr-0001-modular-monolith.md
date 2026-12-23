# ADR 0001: Modular monolith with an independent QA project

Date: 2026-11-29. Status: Accepted for the core implementation through the user's instruction to continue; the Phase 1 local foundation was verified on 2026-11-30. Advanced components remain planned.

## Context

The project must demonstrate financial decisioning and professional QA on a user-reported 16 GB Windows laptop. The applicant is learning enterprise architecture. Core application and QA Levels 1–2 take priority over optional infrastructure.

## Decision

Use React/TypeScript, FastAPI and authoritative PostgreSQL in a modular monolith. Separate authentication, loans, financial calculations, KYC, risk, fraud, decisions, reviews and integration adapters behind explicit interfaces. Keep `qa/` separately installable and configured through URLs and isolated test credentials. Do not import backend business logic to calculate independent QA expected outcomes.

Introduce Neo4j, a visual workflow editor and advisory ML after core acceptance. Graph data is a projection synchronized with a transactional outbox, never a second authoritative ledger. Keep the supplied `documentation/` folder naming, and introduce its subfolders progressively as concrete material is written. The existing workspace directory name is retained; no unnecessary nested project root is created.

## Alternatives

Microservices would demonstrate additional deployment mechanics but introduce distributed failure, infrastructure and debugging work before the domain is verified. A single unstructured backend would start quickly but obscure testable interfaces. SQLite alone would reduce setup but could not verify PostgreSQL constraints, migrations and concurrency behavior.

## Consequences

Local operation and debugging remain manageable. Pure calculation/rule modules can be unit tested, while independent QA verifies external contracts. Deployments initially scale together; service extraction requires measured justification. QA independence still depends on documented schemas, authorized accounts and test environment connectivity.

## Verification and review

Phase 1 must verify version compatibility before installation and must not treat this ADR as approval for setup. Later validation requires successful PostgreSQL integration and a QA invocation that works without application imports. This ADR records a design proposal, not an implemented system.
