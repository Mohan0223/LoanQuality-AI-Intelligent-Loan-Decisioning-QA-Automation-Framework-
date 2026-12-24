# Phase 15 synthetic dataset card

Status: **CONTRACT ONLY — NO TRAINING RUN**

The Phase 15 dataset must be generated from synthetic application records only. It may contain no real names, government identifiers, bank credentials, raw document bytes, passwords, cookies, or protected characteristics. The relational application database remains the source of truth; exported rows are a bounded, versioned modelling snapshot.

## Required manifest

Each training run must persist a manifest containing:

- dataset name and immutable snapshot identifier;
- source schema/migration version and export timestamp;
- aggregate key policy (all rows for one application stay in one partition);
- feature allowlist and feature-schema version;
- target definition and label-generation rule;
- train/validation/test counts and hashes;
- split algorithm and seed;
- transform versions and artifact checksums;
- license/synthetic provenance statement.

## Leakage controls

Post-decision fields, manual-review outcomes, future KYC states, resolution text, notification state, and any field derived from the target are excluded from model features. Splitting occurs before learned transformations. A repeated run with the same manifest and seed must produce identical partition membership and feature schema.

No model artifact or evaluation metric exists yet; this card defines the entry contract for the first approved run.
