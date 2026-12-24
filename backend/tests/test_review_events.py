"""Private assigned event contracts, strict shapes, atomicity and revision fencing."""

from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import delete, event, func, select
from sqlalchemy.exc import IntegrityError
from test_authentication import fixture_user, login
from test_loans import anyio_backend as anyio_backend
from test_loans import api as api
from test_loans import change
from test_loans import owner as owner
from test_loans import sessions as sessions
from test_review_api import body, path, sign_in
from test_review_persistence import ReviewFixture, service
from test_review_persistence import review as review

from app.models import (
    ApplicationStatusHistory,
    AuditLog,
    LoanApplication,
    LoanDecision,
    Notification,
    Permission,
    ReviewEvent,
    Role,
    RolePermission,
)
from app.schemas.reviews import RecordReviewEvent

pytestmark = pytest.mark.anyio


def event_body(kind: str = "COMMENT", **changes: Any) -> dict[str, Any]:
    result: dict[str, Any] = {
        "kind": kind,
        "internal_text": "PRIVATE synthetic review event context.",
    }
    if kind == "RECOMMENDATION":
        result["recommended_outcome"] = "REJECTED"
    if kind == "EVIDENCE_REQUEST":
        result["requested_document_type"] = "INCOME_PROOF"
    return result | changes


@pytest.mark.parametrize("kind", ["COMMENT", "EVIDENCE_REQUEST", "RECOMMENDATION"])
async def test_events_advance_revision_keep_outcome_and_remain_staff_only(
    review: ReviewFixture, kind: str
) -> None:
    await sign_in(review, "admin")
    assert (
        await change(
            review.api.client,
            "POST",
            path(review) + f"/override-grants/{review.grant_id}/revoke",
            {},
        )
    ).status_code == 200
    actor = await sign_in(review, "reviewer")
    with review.api.sessions() as session:
        before = session.scalar(select(func.count()).select_from(ApplicationStatusHistory))
    written = await change(
        review.api.client,
        "POST",
        path(review) + "/events",
        event_body(kind),
        review.command.expected_version,
    )
    assert written.status_code == 201
    data = written.json()["data"]
    assert data["row_version"] == review.command.expected_version + 1
    assert written.headers["etag"] == f'"{data["row_version"]}"'
    assert data["event"]["actor_id"] == str(actor) and data["event"]["kind"] == kind
    history = await review.api.client.get(path(review) + "/events")
    assert history.status_code == 200 and history.headers["cache-control"] == "no-store"
    assert history.json()["data"]["items"] == [data["event"]]
    with review.api.sessions() as session:
        original = session.get(LoanDecision, review.command.prior_decision_id)
        loan = session.get(LoanApplication, review.command.application_id)
        assert original and original.outcome == "MANUAL_REVIEW"
        assert loan and loan.status == "MANUAL_REVIEW" and loan.row_version == data["row_version"]
        audit = session.scalars(
            select(AuditLog).where(AuditLog.event_name == "review.event_recorded")
        ).one()
        assert set(audit.details) == {"event_id", "kind", "previous_version", "next_version"}
        assert session.scalar(select(func.count()).select_from(ApplicationStatusHistory)) == before
        assert session.scalar(select(func.count()).select_from(Notification)) == 0
    await sign_in(review, "owner")
    for url in (
        f"/api/v1/loans/{review.command.application_id}",
        f"/api/v1/loans/{review.command.application_id}/decision",
        "/api/v1/loans",
    ):
        reply = await review.api.client.get(url)
        assert (
            reply.status_code == 200
            and "PRIVATE" not in reply.text
            and "internal_text" not in reply.text
        )
    assert (await review.api.client.get(path(review) + "/events")).status_code == 403


@pytest.mark.parametrize("kind", ["COMMENT", "EVIDENCE_REQUEST", "RECOMMENDATION"])
async def test_event_kind_checks_its_specific_live_permission(
    review: ReviewFixture, kind: str
) -> None:
    await sign_in(review, "reviewer")
    permission = (
        "review:recommend_assigned" if kind == "RECOMMENDATION" else "review:comment_assigned"
    )
    with review.api.sessions() as session:
        role_id = session.scalars(select(Role.id).where(Role.code == "LOAN_OFFICER")).one()
        permission_id = session.scalars(
            select(Permission.id).where(Permission.code == permission)
        ).one()
        session.execute(
            delete(RolePermission).where(
                RolePermission.role_id == role_id, RolePermission.permission_id == permission_id
            )
        )
        session.commit()
    assert (await review.api.client.get(path(review) + "/events")).status_code == 200
    denied = await change(
        review.api.client,
        "POST",
        path(review) + "/events",
        event_body(kind),
        review.command.expected_version,
    )
    assert denied.status_code == 403 and "PRIVATE" not in denied.text
    with review.api.sessions() as session:
        assert session.scalar(select(func.count()).select_from(ReviewEvent)) == 0


@pytest.mark.parametrize(
    "values",
    [
        {"kind": "UNKNOWN"},
        {"kind": "RECOMMENDATION"},
        {"kind": "EVIDENCE_REQUEST"},
        {"recommended_outcome": "APPROVED"},
        {"requested_document_type": "INCOME_PROOF"},
        {"kind": "RECOMMENDATION", "recommended_outcome": "MANUAL_REVIEW"},
        {
            "kind": "RECOMMENDATION",
            "recommended_outcome": "APPROVED",
            "requested_document_type": "INCOME_PROOF",
        },
        {"kind": "EVIDENCE_REQUEST", "requested_document_type": "REAL_PASSPORT"},
        {"internal_text": ""},
        {"internal_text": "  "},
        {"internal_text": " private note"},
        {"internal_text": "private\nnote"},
        {"internal_text": "private\x00note"},
        {"internal_text": "private\u202enote"},
        {"internal_text": "x" * 2001},
        {"internal_text": 123},
        {"actor_id": str(uuid4())},
        {"application_id": str(uuid4())},
        {"created_at": "2026-12-23"},
        {"kind": "RECOMMENDATION", "recommended_outcome": "APPROVED", "internal_text": "short"},
    ],
)
async def test_strict_event_shapes_and_authority_allowlist(values: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        RecordReviewEvent.model_validate(event_body() | values)


async def test_stale_event_or_resolution_conflicts_and_closed_review_rejects_events(
    review: ReviewFixture,
) -> None:
    await sign_in(review, "reviewer")
    written = await change(
        review.api.client,
        "POST",
        path(review) + "/events",
        event_body("RECOMMENDATION"),
        review.command.expected_version,
    )
    assert written.status_code == 201
    for target, payload in (("/events", event_body()), ("/resolve", body(review))):
        assert (
            await change(
                review.api.client,
                "POST",
                path(review) + target,
                payload,
                review.command.expected_version,
            )
        ).status_code == 409
    version = written.json()["data"]["row_version"]
    resolved = await change(
        review.api.client,
        "POST",
        path(review) + "/resolve",
        body(review, outcome="APPROVED"),
        version,
    )
    assert resolved.status_code == 200
    assert (
        await change(review.api.client, "POST", path(review) + "/events", event_body(), version + 1)
    ).status_code == 409
    assert (await review.api.client.get(path(review) + "/events")).json()["data"]["total"] == 1


async def test_event_pagination_is_revision_ordered_and_reassignment_preserves_history(
    review: ReviewFixture,
) -> None:
    original_actor = await sign_in(review, "reviewer")
    version = review.command.expected_version
    for _ in range(3):
        written = await change(
            review.api.client, "POST", path(review) + "/events", event_body(), version
        )
        assert written.status_code == 201
        version = written.json()["data"]["row_version"]
    pages = [
        (
            await review.api.client.get(
                path(review) + "/events", params={"page": n, "page_size": 2}
            )
        ).json()["data"]
        for n in (1, 2)
    ]
    assert [item["next_version"] for page in pages for item in page["items"]] == [
        version,
        version - 1,
        version - 2,
    ]
    assert (await review.api.client.get(path(review) + "/events?page_size=101")).status_code == 422
    assert (await review.api.client.get(path(review) + "/events?page=9")).json()["data"][
        "items"
    ] == []
    new_id, email = fixture_user(review.api, "LOAN_OFFICER")
    await sign_in(review, "admin")
    assert (
        await change(
            review.api.client,
            "PUT",
            path(review) + "/assignment",
            {"reviewer_id": str(new_id), "replace": True},
        )
    ).status_code == 200
    await sign_in(review, "reviewer")
    assert (await review.api.client.get(path(review) + "/events")).status_code == 404
    assert (await login(review.api.client, email)).status_code == 200
    inherited = (await review.api.client.get(path(review) + "/events")).json()["data"]["items"]
    assert len(inherited) == 3 and all(
        item["actor_id"] == str(original_actor) for item in inherited
    )


async def test_event_write_requires_csrf_revision_and_assigned_scope(review: ReviewFixture) -> None:
    await sign_in(review, "reviewer")
    assert (
        await review.api.client.post(path(review) + "/events", json=event_body())
    ).status_code == 403
    assert (
        await change(review.api.client, "POST", path(review) + "/events", event_body())
    ).status_code == 428
    assert (
        await change(review.api.client, "POST", path(review) + "/events", event_body(), '"0"')
    ).status_code == 422
    await sign_in(review, "LOAN_OFFICER")
    existing = await change(
        review.api.client,
        "POST",
        path(review) + "/events",
        event_body(),
        review.command.expected_version,
    )
    absent = await change(
        review.api.client,
        "POST",
        f"/api/v1/reviews/{uuid4()}/events",
        event_body(),
        review.command.expected_version,
    )
    assert existing.status_code == absent.status_code == 404
    assert existing.json()["error"] == absent.json()["error"]


async def test_event_audit_failure_rolls_back_event_and_revision(review: ReviewFixture) -> None:
    with review.api.sessions() as session:
        auth, reviews = service(review, session)

        def fail(mapper: Any, connection: Any, target: AuditLog) -> None:
            if target.event_name == "review.event_recorded":
                raise RuntimeError("Synthetic event audit failure")

        event.listen(AuditLog, "before_insert", fail)
        try:
            with pytest.raises(RuntimeError, match="Synthetic event audit failure"):
                reviews.record_event(
                    auth.authenticate(review.reviewer),
                    review.command.application_id,
                    review.command.expected_version,
                    RecordReviewEvent.model_validate(event_body()),
                )
            session.rollback()
        finally:
            event.remove(AuditLog, "before_insert", fail)
        loan = session.get(LoanApplication, review.command.application_id)
        assert loan and loan.row_version == review.command.expected_version
        assert session.scalar(select(func.count()).select_from(ReviewEvent)) == 0


async def test_database_enforces_event_shapes_and_immutable_text(review: ReviewFixture) -> None:
    with review.api.sessions() as session:
        auth, reviews = service(review, session)
        row = reviews.record_event(
            auth.authenticate(review.reviewer),
            review.command.application_id,
            review.command.expected_version,
            RecordReviewEvent.model_validate(event_body()),
        )
        session.commit()
        with session.begin_nested(), pytest.raises(IntegrityError):
            row.internal_text = "Attempted change to private immutable text"
            session.flush()
        session.expire_all()
        for changes in (
            {"kind": "RECOMMENDATION", "recommended_outcome": None},
            {"kind": "COMMENT", "requested_document_type": "INCOME_PROOF"},
            {"kind": "EVIDENCE_REQUEST", "requested_document_type": None},
        ):
            with session.begin_nested(), pytest.raises(IntegrityError):
                session.add(
                    ReviewEvent(
                        application_id=review.command.application_id,
                        actor_id=row.actor_id,
                        prior_decision_id=row.prior_decision_id,
                        policy_id=row.policy_id,
                        internal_text="Invalid shape of synthetic private event",
                        previous_version=row.next_version,
                        next_version=row.next_version + 1,
                        **changes,
                    )
                )
                session.flush()
