"""Explicit public review projection; never serialize staff records wholesale."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import LoanApplication, ReviewResolution


def public_resolution(resolution: ReviewResolution) -> dict[str, object]:
    return {
        "id": str(resolution.id),
        "prior_decision_id": str(resolution.prior_decision_id),
        "policy_id": str(resolution.policy_id),
        "outcome": resolution.outcome,
        "reason_code": resolution.public_reason_code,
        "resolved_at": resolution.resolved_at.isoformat(),
        "disclaimer": "Synthetic manual review outcome, not a credit offer or disbursement.",
    }


def current_public_resolution(session: Session, loan: LoanApplication) -> dict[str, object] | None:
    # List reads can retain an earlier loan snapshot across READ COMMITTED statements.
    # Never attach a newer resolution to that older state/revision.
    if loan.status not in {"APPROVED", "REJECTED"}:
        return None
    row = session.scalar(
        select(ReviewResolution).where(
            ReviewResolution.application_id == loan.id,
            ReviewResolution.next_version <= loan.row_version,
            ReviewResolution.outcome == loan.status,
        )
    )
    return public_resolution(row) if row is not None else None
