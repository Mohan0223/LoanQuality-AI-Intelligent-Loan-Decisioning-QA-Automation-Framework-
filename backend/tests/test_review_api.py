"""HTTP review ownership, bound writes, strict inputs and public outcome projections."""

from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select
from test_authentication import fixture_user, login
from test_loans import anyio_backend as anyio_backend
from test_loans import api as api
from test_loans import change
from test_loans import owner as owner
from test_loans import sessions as sessions
from test_review_persistence import ReviewFixture, service
from test_review_persistence import review as review

from app.models import (
    Applicant,
    AuditLog,
    DecisionExecution,
    LoanApplication,
    Notification,
    ReviewOverrideGrant,
    ReviewResolution,
    User,
)

pytestmark = pytest.mark.anyio


async def sign_in(review: ReviewFixture, role: str) -> UUID:
    with review.api.sessions() as session:
        auth, _ = service(review, session)
        if role in {"reviewer", "admin"}:
            actor = auth.authenticate(review.reviewer if role == "reviewer" else review.admin)
            identifier, email = actor.user_id, actor.email
        elif role == "owner":
            row = session.execute(
                select(User.id, User.email)
                .join(Applicant, Applicant.user_id == User.id)
                .join(LoanApplication, LoanApplication.applicant_id == Applicant.id)
                .where(LoanApplication.id == review.command.application_id)
            ).one()
            identifier, email = row
        else:
            identifier, email = fixture_user(review.api, role)
    assert (await login(review.api.client, email)).status_code == 200
    return identifier


def body(review: ReviewFixture, **changes: Any) -> dict[str, Any]:
    return {
        "prior_decision_id": str(review.command.prior_decision_id),
        "policy_id": str(review.command.policy_id),
        "outcome": "APPROVED",
        "internal_reason": review.command.internal_reason,
    } | changes


def path(review: ReviewFixture) -> str:
    return f"/api/v1/reviews/{review.command.application_id}"


@pytest.mark.parametrize("outcome", ["APPROVED", "REJECTED"])
async def test_public_resolution_preserves_automatic_evidence_and_historical_replay(
    review: ReviewFixture, outcome: str
) -> None:
    await sign_in(review, "reviewer")
    detail = await review.api.client.get(path(review))
    assert detail.status_code == 200 and detail.headers["cache-control"] == "no-store"
    assert detail.headers["etag"] == f'"{review.command.expected_version}"'
    queued = await review.api.client.get("/api/v1/reviews")
    assert queued.json()["data"]["total"] == 1
    with review.api.sessions() as session:
        execution = session.scalars(
            select(DecisionExecution).where(
                DecisionExecution.application_id == review.command.application_id
            )
        ).one()
        original = execution.response_json
        key = execution.idempotency_key
    result = await change(
        review.api.client,
        "POST",
        path(review) + "/resolve",
        body(review, outcome=outcome),
        review.command.expected_version,
    )
    assert (
        result.status_code == 200
        and result.headers["etag"] == f'"{review.command.expected_version + 1}"'
    )
    public = result.json()["data"]["manual_resolution"]
    assert public["outcome"] == outcome and public["prior_decision_id"] == str(
        review.command.prior_decision_id
    )
    assert set(public) == {
        "id",
        "prior_decision_id",
        "policy_id",
        "outcome",
        "reason_code",
        "resolved_at",
        "disclaimer",
    }
    assert review.command.internal_reason not in result.text
    assert (await review.api.client.get("/api/v1/reviews")).json()["data"]["total"] == 0
    assert (await review.api.client.get("/api/v1/reviews", params={"status": outcome})).json()[
        "data"
    ]["total"] == 1
    private = (await review.api.client.get(path(review))).json()["data"]["resolution"]
    assert private["internal_reason"] == review.command.internal_reason
    duplicate = await change(
        review.api.client,
        "POST",
        path(review) + "/resolve",
        body(review),
        review.command.expected_version,
    )
    assert duplicate.status_code == 409 and review.command.internal_reason not in duplicate.text
    await sign_in(review, "owner")
    loan_path = f"/api/v1/loans/{review.command.application_id}"
    for response in (
        await review.api.client.get(loan_path),
        await review.api.client.get(loan_path + "/decision"),
    ):
        assert (
            response.status_code == 200 and response.json()["data"]["manual_resolution"] == public
        )
        assert review.command.internal_reason not in response.text
        assert "reviewer_id" not in response.text and "grant_id" not in response.text
    listed = (await review.api.client.get("/api/v1/loans")).json()["data"]["items"][0]
    assert (
        listed["assessment"]["outcome"] == "MANUAL_REVIEW" and listed["manual_resolution"] == public
    )
    replay = await change(
        review.api.client,
        "POST",
        loan_path + "/submit-assessment",
        {"accepted_demo_terms": True},
        review.command.expected_version,
        key,
    )
    assert replay.status_code == 200 and replay.json()["data"] == original
    assert replay.headers["Idempotent-Replayed"] == "true"
    with review.api.sessions() as session:
        note = session.scalars(
            select(Notification).where(Notification.template == "REVIEW_OUTCOME")
        ).one()
        assert note.status == "SENT" and note.payload_encrypted is None
        assert session.scalar(select(func.count()).select_from(ReviewResolution)) == 1


@pytest.mark.parametrize("role", ["owner", "admin", "QA_ENGINEER", "RISK_ANALYST", "LOAN_OFFICER"])
async def test_only_current_assignee_can_read_review_detail(
    review: ReviewFixture, role: str
) -> None:
    await sign_in(review, role)
    denied = await review.api.client.get(path(review))
    assert denied.status_code == (404 if role in {"RISK_ANALYST", "LOAN_OFFICER"} else 403)
    assert "PRIVATE" not in denied.text and denied.headers["cache-control"] == "no-store"
    absent = await review.api.client.get(f"/api/v1/reviews/{uuid4()}")
    assert absent.status_code == denied.status_code
    assert absent.json()["error"] == denied.json()["error"]
    if role in {"RISK_ANALYST", "LOAN_OFFICER"}:
        queue = await review.api.client.get("/api/v1/reviews")
        assert queue.status_code == 200 and queue.json()["data"]["items"] == []
    with review.api.sessions() as session:
        audits = list(
            session.scalars(select(AuditLog).where(AuditLog.event_name == "review.access_denied"))
        )
        assert len(audits) == 2 and all(set(item.details) == {"code"} for item in audits)


@pytest.mark.parametrize(
    "changes",
    [
        {"reviewer_id": str(uuid4())},
        {"grant_id": str(uuid4())},
        {"expected_version": 1},
        {"application_id": str(uuid4())},
        {"internal_reason": "          "},
        {"internal_reason": "Synthetic\ninternal reason"},
        {"internal_reason": "x" * 1001},
        {"outcome": "MANUAL_REVIEW"},
        {"policy_id": "not-an-id"},
    ],
)
async def test_resolution_rejects_spoofed_authority_and_malformed_fields(
    review: ReviewFixture, changes: dict[str, object]
) -> None:
    await sign_in(review, "reviewer")
    reply = await change(
        review.api.client,
        "POST",
        path(review) + "/resolve",
        body(review, **changes),
        review.command.expected_version,
    )
    assert reply.status_code == 422 and reply.json()["error"]["code"] == "validation_error"
    assert "PRIVATE" not in reply.text
    with review.api.sessions() as session:
        assert session.scalar(select(func.count()).select_from(ReviewResolution)) == 0


@pytest.mark.parametrize(
    ("version", "status"), [(None, 428), ("8", 422), ('"0"', 422), ('"2147483648"', 422), (1, 409)]
)
async def test_resolution_requires_current_quoted_revision(
    review: ReviewFixture, version: str | int | None, status: int
) -> None:
    await sign_in(review, "reviewer")
    reply = await change(
        review.api.client, "POST", path(review) + "/resolve", body(review), version
    )
    assert reply.status_code == status


@pytest.mark.parametrize("endpoint", ["assignment", "override-grants", "revoke", "resolve"])
async def test_every_review_write_requires_bound_csrf_and_trusted_origin(
    review: ReviewFixture, endpoint: str
) -> None:
    await sign_in(review, "admin" if endpoint != "resolve" else "reviewer")
    target = path(review) + "/" + endpoint
    payload = body(review) if endpoint == "resolve" else {}
    if endpoint == "revoke":
        target = path(review) + f"/override-grants/{review.grant_id}/revoke"
    method = "PUT" if endpoint == "assignment" else "POST"
    for headers in (
        {},
        {
            "Origin": "https://untrusted.example.test",
            "X-CSRF-Token": (review.api.client.cookies.get("lqa_csrf") or ""),
        },
    ):
        reply = await review.api.client.request(method, target, json=payload, headers=headers)
        assert reply.status_code == 403 and reply.json()["error"]["code"] == "csrf_rejected"


async def test_administrative_grant_reissue_revocation_and_scope_over_http(
    review: ReviewFixture,
) -> None:
    reviewer = await sign_in(review, "reviewer")
    denied = await change(
        review.api.client, "POST", path(review) + "/override-grants", {"reviewer_id": str(reviewer)}
    )
    assert denied.status_code == 403
    await sign_in(review, "admin")
    assigned = await change(
        review.api.client, "PUT", path(review) + "/assignment", {"reviewer_id": str(reviewer)}
    )
    assert assigned.status_code == 200
    granted = await change(
        review.api.client,
        "POST",
        path(review) + "/override-grants",
        {"reviewer_id": str(reviewer), "hours": 2},
    )
    assert granted.status_code == 201
    new = granted.json()["data"]["id"]
    with review.api.sessions() as session:
        previous = session.get(ReviewOverrideGrant, review.grant_id)
        assert previous and previous.revoked_at is not None
    for _ in range(2):
        revoked = await change(
            review.api.client, "POST", path(review) + f"/override-grants/{new}/revoke", {}
        )
        assert revoked.status_code == 200
    mismatch = await change(
        review.api.client, "POST", path(review) + f"/override-grants/{uuid4()}/revoke", {}
    )
    assert mismatch.status_code == 404
    await sign_in(review, "reviewer")
    assert (
        await change(
            review.api.client,
            "POST",
            path(review) + "/resolve",
            body(review),
            review.command.expected_version,
        )
    ).status_code == 403


@pytest.mark.parametrize("query", ["page=0", "page_size=101", "status=DRAFT"])
async def test_queue_filters_are_bounded(review: ReviewFixture, query: str) -> None:
    await sign_in(review, "reviewer")
    assert (await review.api.client.get("/api/v1/reviews?" + query)).status_code == 422
