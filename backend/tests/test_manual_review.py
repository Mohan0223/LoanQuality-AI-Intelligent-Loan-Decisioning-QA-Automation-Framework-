"""Resolution authority, stale-evidence and strict-input regression contracts."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.services.manual_review import (
    OverrideGrant,
    ResolutionCommand,
    ReviewConflict,
    ReviewContext,
    prepare_resolution,
)

NOW = datetime(2026, 12, 23, 12, tzinfo=UTC)
APP, DECISION, POLICY, REVIEWER, OWNER, ADMIN, GRANT = (UUID(int=n) for n in range(1, 8))


def grant(**changes: Any) -> OverrideGrant:
    return OverrideGrant.model_validate(
        dict(
            id=GRANT,
            reviewer_id=REVIEWER,
            application_id=APP,
            granted_by=ADMIN,
            starts_at=NOW,
            expires_at=NOW + timedelta(hours=1),
            revoked=False,
        )
        | changes
    )


def context(**changes: Any) -> ReviewContext:
    return ReviewContext.model_validate(
        dict(
            application_id=APP,
            applicant_user_id=OWNER,
            reviewer_id=REVIEWER,
            assigned_reviewer_id=REVIEWER,
            reviewer_roles=frozenset({"LOAN_OFFICER"}),
            reviewer_active=True,
            reviewer_verified=True,
            can_read_assigned=True,
            application_status="MANUAL_REVIEW",
            row_version=8,
            prior_decision_id=DECISION,
            prior_outcome="MANUAL_REVIEW",
            policy_id=POLICY,
            already_resolved=False,
            grant=grant(),
            kyc_status="VERIFIED",
            kyc_revision=3,
            assessed_kyc_revision=3,
            kyc_expires_at=NOW + timedelta(days=1),
        )
        | changes
    )


def command(**changes: Any) -> ResolutionCommand:
    return ResolutionCommand.model_validate(
        dict(
            application_id=APP,
            prior_decision_id=DECISION,
            policy_id=POLICY,
            expected_version=8,
            outcome="APPROVED",
            internal_reason="Synthetic evidence reviewed by assigned officer.",
        )
        | changes
    )


@pytest.mark.parametrize("outcome", ["APPROVED", "REJECTED"])
@pytest.mark.parametrize("role", ["LOAN_OFFICER", "RISK_ANALYST"])
def test_resolution_retains_original_references_without_mutating_context(
    outcome: str, role: str
) -> None:
    facts = context(reviewer_roles=frozenset({role}))
    before = facts.model_dump()
    plan = prepare_resolution(command(outcome=outcome), facts, now=NOW)
    assert plan.outcome == outcome
    assert (plan.prior_decision_id, plan.policy_id, plan.grant_id) == (DECISION, POLICY, GRANT)
    assert (plan.previous_version, plan.next_version) == (8, 9)
    assert plan.public_reason_code == (
        "MANUAL_APPROVAL" if outcome == "APPROVED" else "MANUAL_REJECTION"
    )
    assert facts.model_dump() == before
    assert "Synthetic evidence" not in repr(plan)


@pytest.mark.parametrize(
    "changes",
    [
        {"reviewer_active": False},
        {"reviewer_verified": False},
        {"can_read_assigned": False},
        {"assigned_reviewer_id": None},
        {"assigned_reviewer_id": ADMIN},
        {"applicant_user_id": REVIEWER},
        *[
            {"reviewer_roles": frozenset({role})}
            for role in ("ADMINISTRATOR", "APPLICANT", "QA_ENGINEER")
        ],
    ],
)
def test_assignment_role_and_live_account_are_all_required(changes: dict[str, object]) -> None:
    with pytest.raises(ReviewConflict, match="^review_forbidden$"):
        prepare_resolution(command(), context(**changes), now=NOW)


@pytest.mark.parametrize(
    "value",
    [
        None,
        grant(revoked=True),
        grant(reviewer_id=OWNER),
        grant(application_id=DECISION),
        grant(starts_at=NOW + timedelta(seconds=1)),
        grant(starts_at=NOW - timedelta(hours=1), expires_at=NOW),
    ],
)
def test_override_is_scoped_revocable_and_valid_on_half_open_interval(
    value: OverrideGrant | None,
) -> None:
    with pytest.raises(ReviewConflict, match="^override_grant_required$"):
        prepare_resolution(command(), context(grant=value), now=NOW)


@pytest.mark.parametrize(
    "changes",
    [
        {"application_status": "WITHDRAWN"},
        {"application_status": "APPROVED"},
        {"application_status": "PROCESSING_ERROR"},
        {"prior_outcome": "REJECTED"},
        {"row_version": 9},
        {"already_resolved": True},
        {"policy_id": DECISION},
        {"prior_decision_id": POLICY},
        {"application_id": OWNER, "grant": grant(application_id=OWNER)},
    ],
)
def test_changed_or_terminal_state_cannot_be_resolved(changes: dict[str, object]) -> None:
    with pytest.raises(ReviewConflict, match="^review_state_conflict$"):
        prepare_resolution(command(), context(**changes), now=NOW)


@pytest.mark.parametrize(
    "changes",
    [
        {"kyc_status": "FAILED"},
        {"kyc_status": "PENDING"},
        {"kyc_status": "SERVICE_UNAVAILABLE"},
        {"kyc_revision": 4},
        {"kyc_expires_at": None},
        {"kyc_expires_at": NOW},
    ],
)
def test_approval_requires_current_unexpired_verified_evidence(changes: dict[str, object]) -> None:
    with pytest.raises(ReviewConflict, match="^current_verified_kyc_required$"):
        prepare_resolution(command(), context(**changes), now=NOW)
    assert (
        prepare_resolution(command(outcome="REJECTED"), context(**changes), now=NOW).outcome
        == "REJECTED"
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"internal_reason": "          "},
        {"internal_reason": "short"},
        {"internal_reason": "x" * 1001},
        {"internal_reason": " internal reason"},
        {"internal_reason": "internal\nreason"},
        {"internal_reason": "internal\u202ereason"},
        {"internal_reason": "internal\x00reason"},
        {"expected_version": True},
        {"expected_version": "8"},
        {"expected_version": 0},
        {"outcome": "MANUAL_REVIEW"},
        {"reviewer_id": ADMIN},
        {"grant_id": GRANT},
    ],
)
def test_request_cannot_supply_authority_or_malformed_reason(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        command(**changes)


def test_naive_dates_self_grants_and_invalid_intervals_are_rejected() -> None:
    for changes in (
        {"granted_by": REVIEWER},
        {"expires_at": NOW},
        {"starts_at": NOW.replace(tzinfo=None)},
        {"expires_at": NOW.replace(tzinfo=None)},
    ):
        with pytest.raises(ValidationError):
            grant(**changes)
    with pytest.raises(ValidationError):
        context(kyc_expires_at=NOW.replace(tzinfo=None))
    with pytest.raises(ValueError, match="include a time zone"):
        prepare_resolution(command(), context(), now=NOW.replace(tzinfo=None))


def test_private_reason_is_not_in_fixed_conflict_message_or_model_repr() -> None:
    request = command(internal_reason="PRIVATE SYNTHETIC REVIEW NOTE")
    assert request.internal_reason not in repr(request)
    with pytest.raises(ReviewConflict) as error:
        prepare_resolution(request, context(already_resolved=True), now=NOW)
    assert str(error.value) == error.value.code == "review_state_conflict"
    assert request.internal_reason not in str(error.value)
