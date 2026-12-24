"""Train the isolated Phase 15 synthetic advisory baseline.

This script never calls the application decision engine and writes only the
requested report/model outputs. It uses generated synthetic records so no
real applicant data can enter the experiment.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.ensemble import RandomForestClassifier
from sklearn.tree import DecisionTreeClassifier


SEED = 20261224
FEATURES = ["monthly_income", "monthly_debt", "tenure_months", "employment_type"]


def synthetic_data(size: int = 1200) -> tuple[dict[str, np.ndarray], np.ndarray]:
    rng = np.random.default_rng(SEED)
    income = rng.integers(25_000, 250_000, size=size)
    debt = rng.integers(0, 100_000, size=size)
    tenure = rng.integers(6, 61, size=size)
    employment = rng.choice(np.array(["SALARIED", "SELF_EMPLOYED", "CONTRACT"]), size=size)
    score = income / 100_000 - debt / 80_000 + tenure / 100
    target = (score + (employment == "SALARIED") * 0.25 + rng.normal(0, 0.25, size=size) > 0.8).astype(int)
    return {"monthly_income": income, "monthly_debt": debt, "tenure_months": tenure, "employment_type": employment}, target


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("reports/phase15"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    features, target = synthetic_data()
    indices = np.arange(len(target))
    train, test = train_test_split(indices, test_size=0.2, random_state=SEED, stratify=target)
    numeric = ["monthly_income", "monthly_debt", "tenure_months"]
    categorical = ["employment_type"]
    transform = ColumnTransformer([("numeric", StandardScaler(), numeric), ("categorical", OneHotEncoder(handle_unknown="ignore"), categorical)])
    frame = pd.DataFrame(features)
    candidates = {
        "LogisticRegression": LogisticRegression(random_state=SEED, max_iter=1000),
        "DecisionTree": DecisionTreeClassifier(max_depth=5, random_state=SEED),
        "RandomForest": RandomForestClassifier(n_estimators=120, max_depth=8, random_state=SEED, n_jobs=1),
    }
    results = {}
    fitted: dict[str, Pipeline] = {}
    for name, classifier in candidates.items():
        model = Pipeline([("features", transform), ("classifier", classifier)])
        model.fit(frame.iloc[train], target[train])
        prediction = model.predict(frame.iloc[test])
        probability = model.predict_proba(frame.iloc[test])[:, 1]
        results[name] = {"accuracy": accuracy_score(target[test], prediction), "balanced_accuracy": balanced_accuracy_score(target[test], prediction), "roc_auc": roc_auc_score(target[test], probability)}
        fitted[name] = model
    model = fitted["LogisticRegression"]
    report = {
        "dataset": "phase15-synthetic-baseline-v1",
        "model_version": "phase15-logistic-baseline-v1",
        "feature_schema_version": "phase15-features-v1",
        "explanation_version": "phase15-linear-coefficients-v1",
        "seed": SEED,
        "features": FEATURES,
        "train_count": len(train),
        "test_count": len(test),
        "metrics": results,
        "selected_model": "LogisticRegression",
        "advisory_only": True,
    }
    model_path = args.output / "logistic_baseline.joblib"
    report_path = args.output / "report.json"
    joblib.dump(model, model_path)
    report["artifact_sha256"] = hashlib.sha256(model_path.read_bytes()).hexdigest()
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
