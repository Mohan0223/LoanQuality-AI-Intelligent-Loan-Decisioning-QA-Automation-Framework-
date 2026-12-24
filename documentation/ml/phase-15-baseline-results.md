# Phase 15 baseline result

Status: **LOCAL SYNTHETIC EXPERIMENT — ADVISORY ONLY**

The isolated baseline trainer generated 1,200 synthetic application records with seed `20261224`, split 960/240 by a fixed stratified split, and fit Logistic Regression only on the training partition. No application decision or endpoint consumes this artifact.

Registration metadata: model `phase15-logistic-baseline-v1`, feature schema `phase15-features-v1`, explanation contract `phase15-linear-coefficients-v1`.

| Metric | Held-out result |
| --- | ---: |
| Model | Accuracy | Balanced accuracy | ROC AUC |
| --- | ---: | ---: | ---: |
| Logistic Regression | 0.9083 | 0.9029 | 0.9752 |
| Decision Tree (depth 5) | 0.8792 | 0.8673 | 0.9165 |
| Random Forest (120 trees, depth 8) | 0.8958 | 0.8752 | 0.9761 |

Artifact SHA-256: `028d22a55bb6d2a4dde693e436728eba51b245fa255804301448eeefbee87fd7`.

The experiment was executed twice with the same seed and manifest. Dataset metadata, split counts, all comparison metrics, and the serialized baseline artifact checksum matched exactly.

The executable feature-leakage check also passed: all four approved features were disjoint from the forbidden post-decision, review, KYC-outcome, fraud-indicator, and notification fields.

Logistic Regression remains the documented baseline; no model is promoted based on this single synthetic split. This is not a production-quality claim, fairness assessment, or evidence that the model is superior. Leakage checks, rerun verification, and model registration remain required before any advisory feature is considered.
