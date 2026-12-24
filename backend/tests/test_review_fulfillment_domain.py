"""Owner-bound supplemental uploads and exact, fresh proof acceptance contracts."""

from datetime import UTC, datetime, timedelta, timezone, tzinfo
from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.services.manual_review import ReviewConflict, prepare_resolution
from app.services.review_evidence_domain import EvidenceRequestSnapshot, EvidenceReviewContext
from app.services.review_fulfillment_domain import (
    AcceptanceContext,
    AcceptEvidenceCommand,
    EvidenceOwner,
    FulfillmentCase,
    FulfillmentCommand,
    SubmissionContext,
    SupplementalDocument,
    SupplementalSubmission,
    SupplementalVerification,
    prepare_evidence_acceptance,
    prepare_evidence_submission,
)

NOW = datetime(2026, 12, 24, 12, tzinfo=UTC)
CHECK = NOW + timedelta(minutes=4)
APP, OWNER, REVIEWER, OTHER, DECISION, POLICY, EVENT, REQUEST, SUBMISSION, PROOF, CLAIM = (
    UUID(int=n) for n in range(1, 12)
)
SUBJECT = "SYN-ID-SUPPLEMENTAL-OWNER"
PRIVATE = "PRIVATE synthetic supplemental evidence reviewed."


def case(**changes: Any) -> FulfillmentCase:
    return FulfillmentCase.model_validate(
        dict(
            application_id=APP,
            applicant_user_id=OWNER,
            application_status="MANUAL_REVIEW",
            row_version=13,
            prior_decision_id=DECISION,
            prior_outcome="MANUAL_REVIEW",
            policy_id=POLICY,
            assessed_kyc_revision=3,
            request_prior_decision_id=DECISION,
            request_policy_id=POLICY,
            expected_subject_reference=SUBJECT,
            already_resolved=False,
        )
        | changes
    )


def request(**changes: Any) -> EvidenceRequestSnapshot:
    return EvidenceRequestSnapshot.model_validate(
        dict(
            id=REQUEST,
            application_id=APP,
            source_event_id=EVENT,
            publisher_id=REVIEWER,
            document_type="INCOME_PROOF",
            public_instruction="Provide current synthetic income evidence.",
            created_at=NOW,
            expires_at=NOW + timedelta(hours=72),
        )
        | changes
    )


def owner(**changes: Any) -> EvidenceOwner:
    return EvidenceOwner.model_validate(
        dict(
            user_id=OWNER,
            active=True,
            verified=True,
            roles=frozenset({"APPLICANT"}),
            permissions=frozenset({"loan:read_own", "kyc:manage_own"}),
        )
        | changes
    )


def document(**changes: Any) -> SupplementalDocument:
    return SupplementalDocument.model_validate(
        dict(
            document_type="INCOME_PROOF",
            subject_reference=SUBJECT,
            content_sha256="a" * 64,
            size_bytes=1024,
            format="pdf",
            valid_until=NOW + timedelta(days=7),
        )
        | changes
    )


def upload(**changes: Any) -> FulfillmentCommand:
    return FulfillmentCommand.model_validate(
        dict(
            application_id=APP,
            request_id=REQUEST,
            expected_version=13,
        )
        | changes
    )


def upload_context(**changes: Any) -> SubmissionContext:
    return SubmissionContext.model_validate(
        dict(
            case=case(),
            request=request(),
            owner=owner(),
            has_submission=False,
            remaining_document_slots=20,
            max_file_bytes=5 * 1024 * 1024,
        )
        | changes
    )


def reviewer(**changes: Any) -> EvidenceReviewContext:
    return EvidenceReviewContext.model_validate(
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
            row_version=13,
            prior_decision_id=DECISION,
            prior_outcome="MANUAL_REVIEW",
            policy_id=POLICY,
            already_resolved=False,
        )
        | changes
    )


def submission(**changes: Any) -> SupplementalSubmission:
    return SupplementalSubmission.model_validate(
        dict(
            id=SUBMISSION,
            application_id=APP,
            request_id=REQUEST,
            prior_decision_id=DECISION,
            policy_id=POLICY,
            assessed_kyc_revision=3,
            submitted_by=OWNER,
            document=document(),
            submitted_at=NOW + timedelta(minutes=1),
            previous_version=10,
            next_version=11,
        )
        | changes
    )


def proof(**changes: Any) -> SupplementalVerification:
    return SupplementalVerification.model_validate(
        dict(
            id=PROOF,
            claim_id=CLAIM,
            application_id=APP,
            request_id=REQUEST,
            submission_id=SUBMISSION,
            prior_decision_id=DECISION,
            policy_id=POLICY,
            document_type="INCOME_PROOF",
            subject_reference=SUBJECT,
            content_sha256="a" * 64,
            outcome="VERIFIED",
            started_at=NOW + timedelta(minutes=2),
            lease_until=NOW + timedelta(minutes=4),
            completed_at=NOW + timedelta(minutes=3),
            valid_until=NOW + timedelta(hours=24),
            claim_version=12,
            completed_version=13,
        )
        | changes
    )


def acceptance(**changes: Any) -> AcceptEvidenceCommand:
    return AcceptEvidenceCommand.model_validate(
        dict(
            application_id=APP,
            request_id=REQUEST,
            expected_version=13,
            submission_id=SUBMISSION,
            verification_id=PROOF,
            internal_reason=PRIVATE,
        )
        | changes
    )


def accept_context(**changes: Any) -> AcceptanceContext:
    return AcceptanceContext.model_validate(
        dict(
            case=case(),
            request=request(),
            reviewer=reviewer(),
            submission=submission(),
            verification=proof(),
            latest_claim_id=CLAIM,
            content_available=True,
            already_accepted=False,
        )
        | changes
    )


@pytest.mark.parametrize("size", [1, 5 * 1024 * 1024])
def test_upload_plans_exact_owned_document_without_mutating_request_or_case(size: int) -> None:
    context = upload_context()
    before = context.model_dump()
    plan = prepare_evidence_submission(upload(), context, document(size_bytes=size), now=CHECK)
    assert (plan.application_id, plan.request_id, plan.submitted_by) == (APP, REQUEST, OWNER)
    assert (plan.prior_decision_id, plan.policy_id, plan.assessed_kyc_revision) == (
        DECISION,
        POLICY,
        3,
    )
    assert (plan.previous_version, plan.next_version, plan.submitted_at) == (13, 14, CHECK)
    assert plan.document.size_bytes == size
    assert context.model_dump() == before
    assert SUBJECT not in repr(plan) and "a" * 64 not in repr(plan)
    assert (
        not {"outcome", "status", "kyc_status", "encrypted_content"}
        & type(plan).model_fields.keys()
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"user_id": OTHER},
        {"active": False},
        {"verified": False},
        {"roles": frozenset()},
        *[
            {"roles": frozenset({role})}
            for role in ("ADMINISTRATOR", "LOAN_OFFICER", "RISK_ANALYST", "QA_ENGINEER")
        ],
        {"permissions": frozenset({"loan:read_own"})},
        {"permissions": frozenset({"kyc:manage_own"})},
    ],
)
def test_upload_needs_live_verified_owner_role_and_both_permissions(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ReviewConflict, match="^evidence_fulfillment_forbidden$"):
        prepare_evidence_submission(
            upload(), upload_context(owner=owner(**changes)), document(), now=CHECK
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"application_id": OTHER},
        {"row_version": 14},
        {"already_resolved": True},
        {"prior_outcome": "APPROVED"},
        *[
            {"application_status": value}
            for value in ("DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "WITHDRAWN", "UNKNOWN")
        ],
    ],
)
def test_both_operations_deny_stale_closed_or_changed_case(changes: dict[str, object]) -> None:
    facts = case(**changes)
    with pytest.raises(ReviewConflict, match="^review_state_conflict$"):
        prepare_evidence_submission(upload(), upload_context(case=facts), document(), now=CHECK)
    with pytest.raises(ReviewConflict, match="^review_state_conflict$"):
        prepare_evidence_acceptance(acceptance(), accept_context(case=facts), now=CHECK)


@pytest.mark.parametrize(
    "changes",
    [
        {"id": OTHER},
        {"application_id": OTHER},
        {"cancelled_at": NOW, "cancelled_by": REVIEWER},
    ],
)
def test_both_operations_require_exact_uncancelled_request(changes: dict[str, object]) -> None:
    target = request(**changes)
    with pytest.raises(ReviewConflict, match="^evidence_request_conflict$"):
        prepare_evidence_submission(upload(), upload_context(request=target), document(), now=CHECK)
    with pytest.raises(ReviewConflict, match="^evidence_request_conflict$"):
        prepare_evidence_acceptance(acceptance(), accept_context(request=target), now=CHECK)


@pytest.mark.parametrize(
    "changes", [{"request_prior_decision_id": OTHER}, {"request_policy_id": OTHER}]
)
def test_request_remains_bound_to_original_assessment(changes: dict[str, object]) -> None:
    facts = case(**changes)
    with pytest.raises(ReviewConflict, match="^evidence_request_conflict$"):
        prepare_evidence_submission(upload(), upload_context(case=facts), document(), now=CHECK)
    with pytest.raises(ReviewConflict, match="^evidence_request_conflict$"):
        prepare_evidence_acceptance(acceptance(), accept_context(case=facts), now=CHECK)


def test_request_expiry_boundary_stops_both_operations() -> None:
    at_expiry = request().expires_at
    with pytest.raises(ReviewConflict, match="^evidence_request_conflict$"):
        prepare_evidence_submission(upload(), upload_context(), document(), now=at_expiry)
    with pytest.raises(ReviewConflict, match="^evidence_request_conflict$"):
        prepare_evidence_acceptance(acceptance(), accept_context(), now=at_expiry)


@pytest.mark.parametrize(
    "changes",
    [
        {"has_submission": True},
        {"remaining_document_slots": 0},
        {"max_file_bytes": 1023},
    ],
)
def test_one_immutable_upload_respects_request_and_application_limits(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ReviewConflict, match="^evidence_submission_conflict$"):
        prepare_evidence_submission(upload(), upload_context(**changes), document(), now=CHECK)


@pytest.mark.parametrize(
    "changes",
    [
        {"document_type": "MOCK_PAN"},
        {"subject_reference": "SYN-ID-OTHER"},
        {"valid_until": CHECK},
        {"valid_until": CHECK - timedelta(microseconds=1)},
    ],
)
def test_upload_matches_requested_category_subject_and_unexpired_document(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ReviewConflict, match="^evidence_submission_conflict$"):
        prepare_evidence_submission(upload(), upload_context(), document(**changes), now=CHECK)


@pytest.mark.parametrize("role", ["LOAN_OFFICER", "RISK_ANALYST"])
def test_acceptance_is_explicit_assigned_and_preserves_original_evidence(role: str) -> None:
    facts = accept_context(reviewer=reviewer(reviewer_roles=frozenset({role})))
    before = facts.model_dump()
    plan = prepare_evidence_acceptance(acceptance(), facts, now=CHECK)
    assert (plan.request_id, plan.submission_id, plan.verification_id, plan.claim_id) == (
        REQUEST,
        SUBMISSION,
        PROOF,
        CLAIM,
    )
    assert (plan.prior_decision_id, plan.policy_id, plan.assessed_kyc_revision) == (
        DECISION,
        POLICY,
        3,
    )
    assert (plan.accepted_by, plan.accepted_at, plan.previous_version, plan.next_version) == (
        REVIEWER,
        CHECK,
        13,
        14,
    )
    assert plan.internal_reason == PRIVATE and PRIVATE not in repr(plan)
    assert facts.model_dump() == before
    assert (
        not {"outcome", "status", "kyc_status", "override_grant"} & type(plan).model_fields.keys()
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"reviewer_active": False},
        {"reviewer_verified": False},
        {"can_read_assigned": False},
        {"can_comment_assigned": False},
        {"assigned_reviewer_id": None},
        {"assigned_reviewer_id": OTHER},
        {"reviewer_id": OWNER},
        *[
            {"reviewer_roles": frozenset({role})}
            for role in ("ADMINISTRATOR", "APPLICANT", "QA_ENGINEER")
        ],
    ],
)
def test_acceptance_denies_unassigned_inactive_self_or_incapable_staff(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ReviewConflict, match="^evidence_fulfillment_forbidden$"):
        prepare_evidence_acceptance(
            acceptance(), accept_context(reviewer=reviewer(**changes)), now=CHECK
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"application_id": OTHER},
        {"applicant_user_id": OTHER},
        {"prior_decision_id": OTHER},
        {"policy_id": OTHER},
        {"row_version": 14},
        {"application_status": "WITHDRAWN"},
        {"prior_outcome": "REJECTED"},
        {"already_resolved": True},
    ],
)
def test_reviewer_facts_cannot_describe_another_case_or_revision(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ReviewConflict, match="^review_state_conflict$"):
        prepare_evidence_acceptance(
            acceptance(), accept_context(reviewer=reviewer(**changes)), now=CHECK
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"id": OTHER},
        {"application_id": OTHER},
        {"request_id": OTHER},
        {"prior_decision_id": OTHER},
        {"policy_id": OTHER},
        {"assessed_kyc_revision": 4},
        {"submitted_by": OTHER},
        {"submitted_at": NOW - timedelta(minutes=1)},
        {"submitted_at": CHECK + timedelta(seconds=1)},
        {"document": document(document_type="MOCK_PAN")},
        {"document": document(subject_reference="SYN-ID-OTHER")},
        {"document": document(valid_until=NOW + timedelta(minutes=2))},
    ],
)
def test_acceptance_binds_submission_owner_metadata_and_original_refs(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ReviewConflict, match="^evidence_submission_conflict$"):
        prepare_evidence_acceptance(
            acceptance(), accept_context(submission=submission(**changes)), now=CHECK
        )


@pytest.mark.parametrize("changes", [{"already_accepted": True}, {"content_available": False}])
def test_duplicate_acceptance_or_purged_content_is_not_usable(changes: dict[str, object]) -> None:
    with pytest.raises(ReviewConflict, match="^evidence_submission_conflict$"):
        prepare_evidence_acceptance(acceptance(), accept_context(**changes), now=CHECK)


@pytest.mark.parametrize(
    "changes",
    [
        {"id": OTHER},
        {"claim_id": OTHER},
        {"application_id": OTHER},
        {"request_id": OTHER},
        {"submission_id": OTHER},
        {"prior_decision_id": OTHER},
        {"policy_id": OTHER},
        {"document_type": "MOCK_PAN"},
        {"subject_reference": "SYN-ID-OTHER"},
        {"content_sha256": "b" * 64},
        {"started_at": NOW},
        {"completed_at": CHECK + timedelta(seconds=1), "lease_until": CHECK + timedelta(minutes=1)},
        {"claim_version": 11, "completed_version": 12},
        {"claim_version": 13, "completed_version": 14},
        {"valid_until": CHECK},
        {"valid_until": CHECK - timedelta(microseconds=1)},
        {"outcome": "REJECTED", "valid_until": None},
        {"outcome": "SERVICE_UNAVAILABLE", "valid_until": None},
    ],
)
def test_only_latest_exact_fresh_successful_proof_can_be_accepted(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ReviewConflict, match="^fresh_evidence_verification_required$"):
        prepare_evidence_acceptance(
            acceptance(), accept_context(verification=proof(**changes)), now=CHECK
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"verification": None},
        {"latest_claim_id": None},
        {"latest_claim_id": OTHER},
        {"request": request(expires_at=NOW + timedelta(hours=1))},
        {"submission": submission(document=document(valid_until=NOW + timedelta(hours=1)))},
    ],
)
def test_missing_superseded_or_overlong_proof_fails_closed(changes: dict[str, object]) -> None:
    with pytest.raises(ReviewConflict, match="^fresh_evidence_verification_required$"):
        prepare_evidence_acceptance(acceptance(), accept_context(**changes), now=CHECK)


def test_exact_verification_expiry_is_exclusive_and_other_comment_revisions_are_allowed() -> None:
    facts = accept_context()
    expiry = proof().valid_until
    assert expiry is not None
    assert prepare_evidence_acceptance(acceptance(), facts, now=expiry - timedelta(microseconds=1))
    with pytest.raises(ReviewConflict, match="^fresh_evidence_verification_required$"):
        prepare_evidence_acceptance(acceptance(), facts, now=expiry)
    newer = accept_context(case=case(row_version=14), reviewer=reviewer(row_version=14))
    assert (
        prepare_evidence_acceptance(acceptance(expected_version=14), newer, now=CHECK).next_version
        == 15
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"started_at": NOW.replace(tzinfo=None)},
        {"lease_until": NOW.replace(tzinfo=None)},
        {"lease_until": NOW + timedelta(minutes=2)},
        {"lease_until": NOW + timedelta(minutes=7, microseconds=1)},
        {"lease_until": NOW + timedelta(minutes=3)},
        {"completed_at": NOW.replace(tzinfo=None)},
        {"completed_at": NOW},
        {"completed_version": 14},
        {"valid_until": None},
        {"valid_until": NOW + timedelta(minutes=3)},
        {"valid_until": NOW + timedelta(minutes=3, hours=24, microseconds=1)},
        {"valid_until": NOW.replace(tzinfo=None)},
        {"outcome": "RUNNING"},
        {"outcome": "REJECTED"},
        {"outcome": "SERVICE_UNAVAILABLE"},
        {"claim_version": True},
        {"content_sha256": "bad-hash"},
        {"provider_body": "PRIVATE provider material"},
    ],
)
def test_completed_proof_shape_enforces_aware_bounded_validity_and_revision(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        proof(**changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"expected_version": True},
        {"expected_version": 0},
        {"expected_version": "13"},
        {"application_id": str(APP)},
        {"request_id": str(REQUEST)},
        {"owner_id": OTHER},
        {"document_type": "MOCK_PAN"},
        {"content_sha256": "a" * 64},
        {"verified": True},
        {"expires_at": NOW},
        {"outcome": "APPROVED"},
    ],
)
def test_upload_command_cannot_supply_server_authority_or_document_proof(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        upload(**changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"submission_id": str(SUBMISSION)},
        {"verification_id": str(PROOF)},
        {"internal_reason": "short"},
        {"internal_reason": PRIVATE + "\n"},
        {"internal_reason": " " + PRIVATE},
        {"internal_reason": PRIVATE + "\u200b"},
        {"internal_reason": "x" * 1001},
        {"internal_reason": 1234567890},
        {"accepted_by": OTHER},
        {"claim_id": CLAIM},
        {"accepted_at": NOW},
        {"outcome": "APPROVED"},
        {"kyc_revision": 4},
    ],
)
def test_accept_command_is_strict_and_internal_errors_do_not_echo_reason(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ValidationError) as caught:
        acceptance(**changes)
    assert PRIVATE not in str(caught.value)


@pytest.mark.parametrize(
    "changes",
    [
        {"content_sha256": "g" * 64},
        {"content_sha256": "A" * 64},
        {"content_sha256": "a" * 63},
        {"subject_reference": "REAL-IDENTITY"},
        {"document_type": "REAL_PASSPORT"},
        {"size_bytes": 0},
        {"size_bytes": True},
        {"format": "exe"},
        {"valid_until": NOW.replace(tzinfo=None)},
        {"content": b"PRIVATE raw bytes"},
    ],
)
def test_descriptor_is_bounded_synthetic_metadata_without_raw_bytes(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        document(**changes)


def test_naive_or_backward_current_time_never_produces_a_plan() -> None:
    for invalid in (CHECK.replace(tzinfo=None), NOW - timedelta(seconds=1)):
        with pytest.raises(ValueError):
            prepare_evidence_submission(upload(), upload_context(), document(), now=invalid)
        with pytest.raises(ValueError):
            prepare_evidence_acceptance(acceptance(), accept_context(), now=invalid)


@pytest.mark.parametrize(
    "field,value", [("expected_version", 14), ("internal_reason", PRIVATE + " Changed.")]
)
def test_acceptance_commands_are_frozen(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        setattr(acceptance(), field, value)


@pytest.mark.parametrize(
    "changes",
    [
        {"next_version": 12},
        {"previous_version": True},
        {"submitted_at": NOW.replace(tzinfo=None)},
        {"document": document(valid_until=NOW)},
    ],
)
def test_stored_submission_has_one_revision_increment_and_valid_time(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        submission(**changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"remaining_document_slots": -1},
        {"remaining_document_slots": True},
        {"max_file_bytes": 0},
        {"max_file_bytes": 10 * 1024 * 1024 + 1},
        {"max_file_bytes": "1024"},
    ],
)
def test_server_limits_are_validated_before_planning(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        upload_context(**changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"kyc_status": "PENDING"},
        {"kyc_revision": 4},
        {"kyc_expires_at": CHECK},
    ],
)
def test_accepting_supplement_cannot_bypass_original_kyc_approval_guard(
    changes: dict[str, object],
) -> None:
    from test_manual_review import command as resolution_command
    from test_manual_review import context as resolution_context
    from test_manual_review import grant

    assert prepare_evidence_acceptance(acceptance(), accept_context(), now=CHECK)
    facts = resolution_context(
        **(
            dict(
                grant=grant(starts_at=NOW, expires_at=NOW + timedelta(hours=1)),
                kyc_expires_at=NOW + timedelta(days=1),
            )
            | changes
        )
    )
    with pytest.raises(ReviewConflict, match="^current_verified_kyc_required$"):
        prepare_resolution(resolution_command(), facts, now=CHECK)


@pytest.mark.parametrize(
    "category",
    [
        "SYNTHETIC_IDENTITY",
        "MOCK_PAN",
        "ADDRESS_PROOF",
        "INCOME_PROOF",
        "EMPLOYMENT_PROOF",
    ],
)
@pytest.mark.parametrize("format", ["pdf", "png", "jpeg"])
def test_descriptor_bridge_uses_existing_exact_template_validation(
    category: str, format: str
) -> None:
    from app.services.kyc_io import generate_template, validate_upload

    expires = (NOW + timedelta(days=7)).date()
    key = bytes(range(32))  # Public deterministic test fixture, never an application signing key.
    content = generate_template(APP, category, SUBJECT, expires, format, key)
    validated = validate_upload(
        content,
        "SYN-EVIDENCE." + format,
        {"pdf": "application/pdf", "png": "image/png", "jpeg": "image/jpeg"}[format],
        APP,
        category,
        SUBJECT,
        expires,
        key,
        5 * 1024 * 1024,
    )
    descriptor = document(
        document_type=category,
        format=validated.format,
        content_sha256=validated.sha256,
        size_bytes=validated.size_bytes,
        valid_until=datetime.combine(expires + timedelta(days=1), datetime.min.time(), tzinfo=UTC),
    )
    plan = prepare_evidence_submission(
        upload(), upload_context(request=request(document_type=category)), descriptor, now=CHECK
    )
    assert plan.document.size_bytes == len(content)
    assert plan.document.content_sha256 == validated.sha256


@pytest.mark.parametrize("target", ["request", "document"])
def test_provider_lease_cannot_extend_past_request_or_document_validity(target: str) -> None:
    boundary = NOW + timedelta(hours=1)
    changes: dict[str, object] = {}
    if target == "request":
        changes["request"] = request(expires_at=boundary)
    else:
        changes["submission"] = submission(document=document(valid_until=boundary))
    completed = proof(
        started_at=boundary - timedelta(minutes=1),
        completed_at=boundary - timedelta(seconds=30),
        lease_until=boundary + timedelta(minutes=1),
        valid_until=boundary,
    )
    with pytest.raises(ReviewConflict, match="^fresh_evidence_verification_required$"):
        prepare_evidence_acceptance(
            acceptance(),
            accept_context(verification=completed, **changes),
            now=boundary - timedelta(seconds=15),
        )


@pytest.mark.parametrize("mismatch", ["application", "category", "subject", "bytes"])
def test_foreign_or_modified_template_cannot_supply_document_descriptor(mismatch: str) -> None:
    from app.services.kyc_io import DocumentError, generate_template, validate_upload

    expires = (NOW + timedelta(days=7)).date()
    key = bytes(range(32))
    content = generate_template(
        OTHER if mismatch == "application" else APP,
        "MOCK_PAN" if mismatch == "category" else "INCOME_PROOF",
        "SYN-ID-OTHER" if mismatch == "subject" else SUBJECT,
        expires,
        "pdf",
        key,
    )
    if mismatch == "bytes":
        content += b"modified"
    with pytest.raises(DocumentError) as caught:
        validate_upload(
            content,
            "SYN-EVIDENCE.pdf",
            "application/pdf",
            APP,
            "INCOME_PROOF",
            SUBJECT,
            expires,
            key,
            5 * 1024 * 1024,
        )
    assert caught.value.code == "synthetic_template_required"


def test_offset_times_are_normalized_to_utc_instants() -> None:
    offset = timezone(timedelta(hours=5, minutes=30))
    completed = proof(
        started_at=proof().started_at.astimezone(offset),
        lease_until=proof().lease_until.astimezone(offset),
        completed_at=proof().completed_at.astimezone(offset),
        valid_until=(NOW + timedelta(hours=24)).astimezone(offset),
    )
    assert completed == proof()
    assert completed.started_at.tzinfo is UTC
    plan = prepare_evidence_acceptance(
        acceptance(), accept_context(verification=completed), now=CHECK.astimezone(offset)
    )
    assert plan.accepted_at == CHECK and plan.accepted_at.tzinfo is UTC


def test_repeated_wall_clock_hour_does_not_extend_verification_lease() -> None:
    class FoldZone(tzinfo):
        def utcoffset(self, value: datetime | None) -> timedelta:
            return timedelta(hours=-5 if value is not None and value.fold else -4)

        def dst(self, value: datetime | None) -> timedelta:
            return timedelta(0)

        def tzname(self, value: datetime | None) -> str:
            return "Synthetic repeated-hour test zone"

    zone = FoldZone()
    # Same tzinfo, two wall-clock minutes, but 62 elapsed minutes across a repeated hour.
    started = datetime(2026, 11, 1, 1, 10, tzinfo=zone, fold=0)
    lease = datetime(2026, 11, 1, 1, 12, tzinfo=zone, fold=1)
    with pytest.raises(ValidationError, match="bounded claim lease"):
        proof(started_at=started, lease_until=lease, completed_at=started + timedelta(seconds=1))
