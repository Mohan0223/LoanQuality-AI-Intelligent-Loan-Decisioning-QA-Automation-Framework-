# Phase 15 — Advisory ML and model testing

Status: **STARTED / DESIGN AND DATA CONTRACT ONLY**.

Phase 15 is an advisory modelling work package. Model output must never bypass the authoritative PostgreSQL decision, policy, KYC, ownership, or manual-review controls. No production or regulated lending claim is made.

## Initial scope

- Use only licensed or newly generated synthetic records.
- Freeze a versioned dataset manifest before any split or transform.
- Keep train, validation, and held-out test partitions disjoint by application aggregate.
- Fit every learned transform on the training partition only.
- Establish Logistic Regression as the baseline, then compare Decision Tree, Random Forest, and XGBoost only if approved dependencies are installed.
- Register model version, feature schema, split seed, metrics, artifact checksum, and explanation version.
- Report measured results only; do not assume an algorithm is superior.

## Entry gate

The approved baseline dependencies are installed in the local backend environment and declared in `backend/requirements.in`: NumPy 2.2.2, pandas 2.2.3, scikit-learn 1.6.1, and joblib 1.4.2. Training is still disabled until a synthetic dataset manifest and authorized feature allowlist are selected. No model, prediction endpoint, or decision integration is claimed.

## Exit evidence

Required evidence is a dataset card, model cards, leakage checks, fixed-split held-out metrics, reproducibility rerun, artifact checksums, and tests proving that model failure or uncertainty routes to the existing manual-review/processing-error behavior rather than a fabricated approval or rejection.
