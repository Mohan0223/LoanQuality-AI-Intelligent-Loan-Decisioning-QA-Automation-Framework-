"""Validate the Phase 15 modelling feature allowlist."""

from train_phase15_baseline import FEATURES


FORBIDDEN = {
    "decision_outcome",
    "manual_review_status",
    "resolution_reason",
    "kyc_status_after_submission",
    "notification_status",
    "fraud_indicator",
    "created_after_decision",
    "gender",
    "religion",
    "caste",
    "ethnicity",
    "disability",
    "marital_status",
}


def main() -> None:
    overlap = sorted(set(FEATURES) & FORBIDDEN)
    if overlap:
        raise SystemExit(f"Leaking features detected: {overlap}")
    print(f"Feature leakage check passed: {len(FEATURES)} approved features; no forbidden overlap.")


if __name__ == "__main__":
    main()
