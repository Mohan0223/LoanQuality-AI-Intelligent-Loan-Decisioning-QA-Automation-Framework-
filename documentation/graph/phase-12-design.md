# Phase 12 graph design — implementation gated

Status: **DESIGN_ONLY / NOT_IMPLEMENTED / NOT_RUN**,23 December2026. No Neo4j server/driver, graph migration, worker, endpoint or fraud rule has been installed, enabled or executed. This document stages the requested Phase12 while respecting the original core-first requirement.

## Entry gate and current evidence

The master prompt's Section6 says: **“Complete Levels 1 and 2 before investing substantial time in optional infrastructure.”** Level2 explicitly includes GitHub Actions. The [delivery plan](../planning/04-delivery-plan.md) also places W13/DEP09 after the core gate and requires an explicit documented exception to dependency order. Generic phase continuation is not recorded as an exception.

Local applicant/decision/POM/API/SQL evidence exists through Phase11. Hosted CI subsequently passed at fdd7c67 (see the core readiness record); the initial preflight lacked that evidence. Human acceptance remains pending; the minimal assigned manual-review resolution, scoped audit visibility, outcome notification and release/recovery work identified as Core are not fully implemented/accepted. Review routing is not resolution. Existing legacy Newman high/moderate advisories remain documented limitations. No full core acceptance or graph completion is claimed.

Prepared now: this graph/outbox contract,26 planned graph cases in the editable manual pack, and a core-CI workflow candidate with a privacy-scoped report exporter. See [core readiness](../testing/core-readiness-before-graph.md). Neo4j installation and application integration wait for the gate or an explicit owner-approved scope exception. Neither missing future graph capability nor an unexecuted case is entered as a discovered bug.

## Proposed relational authority and graph model

PostgreSQL remains authoritative. Graph data is a rebuildable, versioned projection of explicitly permitted synthetic facts. It cannot independently change loan ownership, policy, financial values or decision history. No device fingerprint, real government identifier, bank credential, document body, raw email, password, cookie, score/income detail or protected characteristic is projected.

```mermaid
graph LR
    A[Applicant] -->|SUBMITTED| L[LoanApplication]
    A -->|HAS_IDENTITY| I[SyntheticIdentity]
    A -->|USES_CONTACT| C[Contact]
    A -->|USED_DEVICE| D[Device]
    A -->|USES_ACCOUNT| B[SyntheticBankAccount]
    A -->|RESIDES_AT| R[Address]
```

All seven node kinds have namespace, stable id, source_system, synthetic_reference, created_at, updated_at and status. Applicant/application ids come from their PostgreSQL UUIDs. Identifier-node ids must come from a canonical synthetic-reference registry in PostgreSQL; implementations must not invent independent Neo4j UUIDs on every retry. A namespace distinguishes development/test and, for QA, the fixture run; every lookup/write/relationship is scoped to it. This is a projection-isolation boundary, not a new tenant-authority system.

| Node | Available source / limit |
| --- | --- |
| Applicant | Stable relational applicant/user linkage; existing authorization remains authoritative. |
| LoanApplication | Relational loan UUID, owning applicant and permitted lifecycle metadata. |
| SyntheticIdentity | Generated KYC reference after source validation; expiry/replacement must be represented. |
| Contact | Existing synthetic contact reference only; no raw contact details. |
| Device | Future explicit generated device fixture/input; current code does not collect one. |
| SyntheticBankAccount | Future synthetic account reference; no real banking details or current API claim. |
| Address | Existing synthetic address reference, not a physical address. |

Shared identifiers are derived through common nodes. Do not materialize all applicant-to-applicant `SHARES_IDENTIFIER_WITH` edges: that duplicates evidence and can grow quadratically. The requested relationship is a derived result/visualization label, not an authority record. Application links are owned by exactly one applicant; shared identifier nodes must never cause foreign loan ownership links.

## Proposed constraints, writes and lookup

Plan a named composite uniqueness constraint on `(namespace,id)` for each label, plus appropriately indexed `(namespace,synthetic_reference)` lookups when justified by the selected Neo4j version/edition. Uniqueness alone does not require values to exist; the adapter must reject absent/blank namespace/id/source/reference and malformed UUIDs before writes. Validate actual edition capabilities and syntax at installation; no schema deployment is implied here. The [Neo4j constraint reference](https://neo4j.com/docs/cypher-manual/current/schema/constraints/create-constraints/) describes these distinctions.

Illustrative candidate syntax, **not executed**:

```cypher
CREATE CONSTRAINT applicant_projection_identity IF NOT EXISTS
FOR (n:Applicant) REQUIRE (n.namespace, n.id) IS UNIQUE;

MATCH (a:Applicant {namespace: $namespace, id: $applicant_id})
MATCH (a)-[:HAS_IDENTITY]->(i:SyntheticIdentity {namespace: $namespace})
MATCH (other:Applicant {namespace: $namespace})-[:HAS_IDENTITY]->(i)
WHERE other.id <> a.id
RETURN DISTINCT other.id
ORDER BY other.id
LIMIT $candidate_limit;
```

Labels and relationship types come only from a static allowlist; user strings never become Cypher source. Values use parameters. Reject unsupported labels, identifiers, namespace and unbounded limits. Every returned node and relationship must belong to the authorized projection namespace; a foreign namespace may not be reached by traversing an incorrectly linked edge. No unrestricted variable-length traversal is exposed.

The future adapter must use a single Neo4j transaction to merge stable nodes/edges and apply the aggregate version. `MERGE` alone is not proof of concurrent uniqueness. Constraint protection, serialization/fencing and actual two-worker integration tests are required. For replacement, remove only obsolete outgoing facts owned by the current aggregate, not shared identifier nodes that other applicants still use. Tombstones block older updates from resurrecting removed data. Graph uniqueness/index creation is a maintenance action with explicit credentials, separate from least-privilege application query access.

Lookups are internal, assigned-evaluator operations. The server derives scope/applicant id from the permitted application; callers cannot supply arbitrary victim UUIDs or namespaces. Applicant responses expose only approved high-level reasons and never other applicants' identifiers, internal counts/links or provider/graph evidence. Staff base roles alone are not assignment.

## Proposed transactional outbox contract

The existing notification table is not a graph outbox. No graph outbox table currently exists. Use an additive migration at the next unallocated revision when implementation begins; do not reserve a revision that could collide with core work.

Within the same PostgreSQL transaction as a relevant source change, increment a dedicated monotonic **projection revision** for the affected applicant aggregate and insert a unique outbox event. Loan row_version alone is insufficient because profile/KYC/identifier changes can affect graph evidence without incrementing that loan revision. The aggregate snapshot contains its complete allowed current facts and owned application links. Source lock ordering must be reviewed against existing actor/application/claim locks before integration, rather than silently introducing a conflicting order.

Proposed durable event fields: event UUID, namespace, applicant aggregate UUID, projection revision, payload schema version, permitted fact snapshot, creation time, status, attempt count, next attempt time, claim UUID, lease expiry, coded last failure and delivery/completion timestamps. Enforce unique(namespace,aggregate,revision). Private credentials/document bodies must not appear in payload/error fields. Events have append-only identity/payload; delivery status fields may change under their claim. Record source and delivered revisions separately.

Lifecycle: PENDING → CLAIMED → DELIVERED; transient failure schedules bounded retry; expired claim is reclaimable with a new fence; nonretryable/attempt-limit failure becomes DEAD_LETTER and requires explicit recovery. Retry limits/backoff/lease values must be configured and verified during implementation, not invented as measured values now. Outbox failures cannot undo an already committed source transaction, and workers do not hold PostgreSQL source locks while waiting on Neo4j.

The worker claims a bounded batch with PostgreSQL row locks/`SKIP LOCKED`, commits its lease, and performs the versioned graph transaction. After graph commit, it marks delivery only if the durable claim UUID still matches. A crash after graph commit but before SQL acknowledgement causes redelivery; applying the same snapshot must produce no duplicate node/edge. An older projection event must not overwrite a newer version, even if an older worker returns late. The Neo4j version check and mutation must be serialized atomically within its graph transaction; a read-before-write check outside that transaction is insufficient. These are proposed contracts requiring real integration tests, not implemented guarantees.

Reconciliation compares source projection revision and owned relationship membership with the graph, repairs from canonical snapshots, and records exact affected aggregates. It must detect orphan/mis-scoped edges, duplicate nodes and partially projected facts. Rebuild uses bounded source pages and explicit graph namespace; no unrestricted `MATCH (n) DETACH DELETE n` cleanup. Test cleanup removes only the verified fixture namespace. Backup/export/recovery operations remain separately planned.

## Fraud evidence and failure semantics

Versioned indicators may include duplicate synthetic identity, duplicate/repeated applications, shared contacts/devices/accounts, inconsistent allowed source facts, expired/mismatched evidence and relationship summaries. Sharing can have legitimate explanations. Never label an applicant a fraudster from graph connectivity alone. Weight/threshold changes require documented, tested policy/versioning; no graph score thresholds are approved by this design.

The graph result must distinguish AVAILABLE, PENDING/STALE, UNAVAILABLE and INCONSISTENT/TRUNCATED. A successful empty neighborhood is different from no projection, stale revision or an unavailable database. Candidate caps/timeouts cannot silently turn a truncated result into a low-risk signal. Record source/projected revisions, lookup time, algorithm/schema versions, bounded aggregate counts, coded indicators and completeness flags. Freeze the used summary with the decision's evidence so a later graph change cannot rewrite historical replay.

Before graph capability is enabled, the current default policy and bounded mock fraud contracts remain unchanged. After enablement, required technical lookup failure follows the established PROCESSING_ERROR/503 contract without a fabricated business rejection; missing/stale/uncertain evidence follows explicit UNKNOWN/manual-review policy. Neither failure mode can be coerced to LOW. Optional/advisory graph mode must be labeled as such and cannot quietly become a mandatory decision dependency.

## Implementation exit evidence still required

Use an isolated actual Neo4j database/namespace with pinned server/driver versions selected after entry approval. Execute node/edge constraints, concurrent duplicate delivery, crash/restart, out-of-order/late claims, replacement/tombstones, timeout/unavailable/stale behavior, reconciliation, owner/assignment denial and fixture isolation cases. Verify SQL-to-outbox atomicity with real PostgreSQL. Document observed server versions, migrations, resource usage, report counts and bounded sensitive-evidence checks. No mock-only suite or planned test count satisfies this exit.
