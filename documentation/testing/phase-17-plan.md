# Phase 17 — QA dashboard, observability, recovery, and reporting

Status: **STARTED / EVIDENCE CONTRACT GATE**.

This phase organizes verified QA evidence and operational recovery records. It does not claim production observability, backup success, or hosted deployment until those systems are exercised.

## Required dashboard facts

- source commit and environment identity;
- suite name, test count, pass/fail/error/skip counts;
- report and artifact hashes;
- migration/schema revision and database target class;
- browser/tool versions where applicable;
- explicit deferred, failed, and not-run scopes;
- no credentials, tokens, document bodies, or raw personal data.

## Recovery evidence

Recovery records must identify the backup source, restore target, migration revision, observed restore duration, validation queries, and cleanup result. RPO/RTO values are observations, not assumed guarantees.

## Exit gate

The phase exits only when dashboard exports are reproducible, report references resolve, sensitive-data scans pass, and recovery has been executed against an isolated target. Until then this document is a contract, not an operational readiness claim.
