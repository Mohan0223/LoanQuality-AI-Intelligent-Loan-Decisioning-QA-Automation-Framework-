"""Evidence-request authority, immutable publication and public lifecycle contracts."""

from datetime import UTC, datetime, timedelta, timezone
from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.services.manual_review import ReviewConflict
from app.services.review_evidence_domain import (
    CancelEvidenceCommand,
    EvidencePublishContext,
    EvidenceRequestSnapshot,
    PublishEvidenceCommand,
    evidence_request_status,
    prepare_evidence_cancellation,
    prepare_evidence_publication,
    public_evidence_request,
)

NOW = datetime(2026, 12, 24, 12, tzinfo=UTC)
APP, OWNER, REVIEWER, OTHER, DECISION, POLICY, EVENT, REQUEST = (UUID(int=n) for n in range(1, 9))
PUBLIC = "Please provide a current synthetic income document."


def context(**changes: Any) -> EvidencePublishContext:
    return EvidencePublishContext.model_validate(
        dict(
            application_id=APP,
            applicant_user_id=OWNER,
            reviewer_id=REVIEWER,
            assigned_reviewer_id=REVIEWER,
            reviewer_roles=frozenset({"LOAN_OFFICER"}),
            reviewer_active=True,
            reviewer_verified=True,
            can_read_assigned=True,
            can_comment_assigned=True,
            application_status="MANUAL_REVIEW",
            row_version=9,
            prior_decision_id=DECISION,
            prior_outcome="MANUAL_REVIEW",
            policy_id=POLICY,
            already_resolved=False,
            source_event_id=EVENT,
            source_application_id=APP,
            source_prior_decision_id=DECISION,
            source_policy_id=POLICY,
            source_kind="EVIDENCE_REQUEST",
            source_document_type="INCOME_PROOF",
            source_already_published=False,
        )
        | changes
    )


def command(**changes: Any) -> PublishEvidenceCommand:
    return PublishEvidenceCommand.model_validate(
        dict(
            application_id=APP,
            source_event_id=EVENT,
            expected_version=9,
            public_instruction=PUBLIC,
        )
        | changes
    )


def snapshot(**changes: Any) -> EvidenceRequestSnapshot:
    return EvidenceRequestSnapshot.model_validate(
        dict(
            id=REQUEST,
            application_id=APP,
            source_event_id=EVENT,
            publisher_id=REVIEWER,
            document_type="INCOME_PROOF",
            public_instruction=PUBLIC,
            created_at=NOW,
            expires_at=NOW + timedelta(hours=72),
        )
        | changes
    )


def cancel(**changes: Any) -> CancelEvidenceCommand:
    return CancelEvidenceCommand.model_validate(
        dict(application_id=APP, request_id=REQUEST, expected_version=9) | changes
    )


@pytest.mark.parametrize("role", ["LOAN_OFFICER", "RISK_ANALYST"])
@pytest.mark.parametrize("hours", [1, 72, 168])
def test_publication_binds_source_category_actor_revision_and_bounded_expiry(
    role: str, hours: int
) -> None:
    facts = context(reviewer_roles=frozenset({role}))
    before = facts.model_dump()
    plan = prepare_evidence_publication(command(valid_for_hours=hours), facts, now=NOW)
    assert (plan.application_id, plan.source_event_id, plan.publisher_id) == (APP, EVENT, REVIEWER)
    assert plan.document_type == "INCOME_PROOF"
    assert (plan.previous_version, plan.next_version) == (9, 10)
    assert plan.public_instruction == PUBLIC
    assert plan.created_at == NOW
    assert plan.expires_at == NOW + timedelta(hours=hours)
    assert facts.model_dump() == before
    assert PUBLIC not in repr(plan)
    assert PUBLIC not in repr(command())
    assert (
        not {"internal_text", "outcome", "kyc_revision", "grant_id"}
        & type(plan).model_fields.keys()
    )


@pytest.mark.parametrize(
    "category",
    ["SYNTHETIC_IDENTITY", "MOCK_PAN", "ADDRESS_PROOF", "INCOME_PROOF", "EMPLOYMENT_PROOF"],
)
def test_all_supported_categories_come_from_server_loaded_source(category: str) -> None:
    plan = prepare_evidence_publication(command(), context(source_document_type=category), now=NOW)
    assert plan.document_type == category


@pytest.mark.parametrize(
    "changes",
    [
        {"reviewer_active": False},
        {"reviewer_verified": False},
        {"can_read_assigned": False},
        {"can_comment_assigned": False},
        {"assigned_reviewer_id": None},
        {"assigned_reviewer_id": OTHER},
        {"applicant_user_id": REVIEWER},
        *[
            {"reviewer_roles": frozenset({role})}
            for role in ("APPLICANT", "ADMINISTRATOR", "QA_ENGINEER")
        ],
    ],
)
def test_publish_and_cancel_require_live_assigned_staff_with_both_capabilities(
    changes: dict[str, object],
) -> None:
    facts = context(**changes)
    with pytest.raises(ReviewConflict, match="^review_forbidden$"):
        prepare_evidence_publication(command(), facts, now=NOW)
    with pytest.raises(ReviewConflict, match="^review_forbidden$"):
        prepare_evidence_cancellation(cancel(), facts, snapshot(), now=NOW)


@pytest.mark.parametrize(
    "changes",
    [
        {"row_version": 10},
        {"application_id": OTHER},
        {"already_resolved": True},
        {"prior_outcome": "APPROVED"},
        *[
            {"application_status": status}
            for status in ("DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "WITHDRAWN", "UNKNOWN")
        ],
    ],
)
def test_stale_or_closed_review_blocks_both_mutations(changes: dict[str, object]) -> None:
    facts = context(**changes)
    with pytest.raises(ReviewConflict, match="^review_state_conflict$"):
        prepare_evidence_publication(command(), facts, now=NOW)
    with pytest.raises(ReviewConflict, match="^review_state_conflict$"):
        prepare_evidence_cancellation(cancel(), facts, snapshot(), now=NOW)


@pytest.mark.parametrize(
    "changes",
    [
        {"source_event_id": OTHER},
        {"source_application_id": OTHER},
        {"source_prior_decision_id": OTHER},
        {"source_policy_id": OTHER},
        {"source_kind": "COMMENT"},
        {"source_kind": "RECOMMENDATION"},
        {"source_document_type": None},
        {"source_already_published": True},
    ],
)
def test_source_must_be_unpublished_evidence_event_of_same_assessment(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ReviewConflict, match="^evidence_request_conflict$"):
        prepare_evidence_publication(command(), context(**changes), now=NOW)


@pytest.mark.parametrize(
    "changes",
    [
        {"valid_for_hours": 0},
        {"valid_for_hours": 169},
        {"valid_for_hours": "72"},
        {"valid_for_hours": True},
        {"expected_version": 0},
        {"expected_version": "9"},
        {"expected_version": True},
        {"application_id": str(APP)},
        {"source_event_id": str(EVENT)},
        {"public_instruction": "too short"},
        {"public_instruction": "x" * 1001},
        {"public_instruction": PUBLIC + "\n"},
        {"public_instruction": " " + PUBLIC},
        {"public_instruction": "Synthetic\x00 evidence"},
        {"public_instruction": "Synthetic\u200b evidence"},
        {"public_instruction": "Synthetic\u202e evidence"},
        {"public_instruction": 1234567890},
        {"publisher_id": OTHER},
        {"document_type": "MOCK_PAN"},
        {"expires_at": NOW},
        {"internal_text": "This private event must never become a public instruction."},
    ],
)
def test_command_rejects_coercion_spoofed_authority_and_unsafe_text(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ValidationError) as caught:
        command(**changes)
    assert PUBLIC not in str(caught.value)


@pytest.mark.parametrize("text", ["x" * 10, "x" * 1000])
def test_instruction_length_endpoints_are_accepted(text: str) -> None:
    assert command(public_instruction=text).public_instruction == text


@pytest.mark.parametrize(
    ("status", "elapsed", "expected"),
    [
        ("MANUAL_REVIEW", timedelta(0), "OPEN"),
        ("MANUAL_REVIEW", timedelta(hours=72, microseconds=-1), "OPEN"),
        ("MANUAL_REVIEW", timedelta(hours=72), "EXPIRED"),
        ("MANUAL_REVIEW", timedelta(days=4), "EXPIRED"),
        ("APPROVED", timedelta(0), "CLOSED"),
        ("REJECTED", timedelta(days=4), "CLOSED"),
        ("WITHDRAWN", timedelta(0), "CLOSED"),
        ("UNKNOWN", timedelta(0), "CLOSED"),
    ],
)
def test_effective_status_is_derived_without_mutating_request(
    status: str, elapsed: timedelta, expected: str
) -> None:
    request = snapshot()
    before = request.model_dump()
    assert (
        evidence_request_status(request, application_status=status, now=NOW + elapsed) == expected
    )
    assert request.model_dump() == before


def test_cancellation_advances_once_and_preserves_first_actor_on_fresh_repeat() -> None:
    original = snapshot()
    plan = prepare_evidence_cancellation(cancel(), context(), original, now=NOW)
    assert plan.changed
    assert (plan.previous_version, plan.next_version) == (9, 10)
    assert plan.cancelled_at == NOW
    assert plan.cancelled_by == REVIEWER
    assert original.cancelled_at is None
    cancelled = snapshot(cancelled_at=NOW, cancelled_by=REVIEWER)
    # Reassignment does not rewrite the original cancellation actor/time.
    facts = context(row_version=10, reviewer_id=OTHER, assigned_reviewer_id=OTHER)
    repeated = prepare_evidence_cancellation(
        cancel(expected_version=10), facts, cancelled, now=NOW + timedelta(hours=1)
    )
    assert not repeated.changed
    assert (repeated.previous_version, repeated.next_version) == (10, 10)
    assert (repeated.cancelled_by, repeated.cancelled_at) == (REVIEWER, NOW)
    with pytest.raises(ReviewConflict, match="^review_state_conflict$"):
        prepare_evidence_cancellation(cancel(), facts, cancelled, now=NOW)
    assert (
        evidence_request_status(
            cancelled, application_status="APPROVED", now=NOW + timedelta(days=8)
        )
        == "CANCELLED"
    )


@pytest.mark.parametrize("changes", [{"id": OTHER}, {"application_id": OTHER}])
def test_cancel_cannot_target_another_request_or_application(changes: dict[str, object]) -> None:
    with pytest.raises(ReviewConflict, match="^evidence_request_conflict$"):
        prepare_evidence_cancellation(cancel(), context(), snapshot(**changes), now=NOW)


def test_expired_request_cannot_be_cancelled_or_republished() -> None:
    with pytest.raises(ReviewConflict, match="^evidence_request_conflict$"):
        prepare_evidence_cancellation(
            cancel(), context(), snapshot(), now=NOW + timedelta(hours=72)
        )
    with pytest.raises(ReviewConflict, match="^evidence_request_conflict$"):
        prepare_evidence_publication(
            command(), context(source_already_published=True), now=NOW + timedelta(days=4)
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"created_at": NOW.replace(tzinfo=None)},
        {"expires_at": NOW.replace(tzinfo=None)},
        {"expires_at": NOW},
        {"expires_at": NOW + timedelta(minutes=59)},
        {"expires_at": NOW + timedelta(hours=168, microseconds=1)},
        {"cancelled_by": REVIEWER},
        {"cancelled_at": NOW},
        {"cancelled_at": NOW.replace(tzinfo=None), "cancelled_by": REVIEWER},
        {"cancelled_at": NOW - timedelta(seconds=1), "cancelled_by": REVIEWER},
        {"document_type": "REAL_PASSPORT"},
        {"internal_text": "Private content is not a public request field."},
    ],
)
def test_snapshot_rejects_invalid_lifecycle_and_private_payload(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        snapshot(**changes)


def test_public_projection_has_exact_allowlist_and_hides_staff_source_references() -> None:
    request = snapshot(cancelled_at=NOW, cancelled_by=REVIEWER)
    result = public_evidence_request(request, application_status="MANUAL_REVIEW", now=NOW)
    assert result.model_dump() == dict(
        id=REQUEST,
        document_type="INCOME_PROOF",
        public_instruction=PUBLIC,
        status="CANCELLED",
        created_at=NOW,
        expires_at=NOW + timedelta(hours=72),
        cancelled_at=NOW,
    )
    assert PUBLIC not in repr(result)
    assert PUBLIC not in repr(request)


def test_time_zone_offsets_represent_the_same_instant() -> None:
    offset_now = NOW.astimezone(timezone(timedelta(hours=5, minutes=30)))
    plan = prepare_evidence_publication(command(), context(), now=offset_now)
    assert plan.expires_at == NOW + timedelta(hours=72)
    assert (
        evidence_request_status(snapshot(), application_status="MANUAL_REVIEW", now=offset_now)
        == "OPEN"
    )


def test_naive_or_backward_clocks_fail_without_a_plan() -> None:
    naive = NOW.replace(tzinfo=None)
    with pytest.raises(ValueError, match="time zones"):
        prepare_evidence_publication(command(), context(), now=naive)
    with pytest.raises(ValueError, match="time zones"):
        prepare_evidence_cancellation(cancel(), context(), snapshot(), now=naive)
    for invalid in (naive, NOW - timedelta(microseconds=1)):
        with pytest.raises(ValueError):
            public_evidence_request(snapshot(), application_status="MANUAL_REVIEW", now=invalid)
    with pytest.raises(ValueError, match="recorded cancellation"):
        evidence_request_status(
            snapshot(cancelled_at=NOW + timedelta(seconds=1), cancelled_by=REVIEWER),
            application_status="MANUAL_REVIEW",
            now=NOW,
        )


@pytest.mark.parametrize(
    ("field", "value"), [("valid_for_hours", 168), ("public_instruction", PUBLIC + " Changed.")]
)
def test_validated_models_are_frozen_and_errors_do_not_echo_instruction(
    field: str, value: object
) -> None:
    with pytest.raises(ValidationError):
        setattr(command(), field, value)
    with pytest.raises(ValidationError) as caught:
        command(public_instruction=PUBLIC + "\x00")
    assert PUBLIC not in str(caught.value)
    assert caught.value.errors(include_input=False)[0]["type"] == "value_error"


@pytest.mark.parametrize(
    "changes",
    [
        {"expected_version": True},
        {"expected_version": 0},
        {"request_id": str(REQUEST)},
        {"cancelled_by": OTHER},
        {"cancelled_at": NOW},
    ],
)
def test_cancellation_command_is_strict_and_server_binds_actor_time(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        cancel(**changes)
