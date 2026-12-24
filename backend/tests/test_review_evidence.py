"""Transactional request publication, owner projection, cancellation and local mail."""

import json
from datetime import timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, event, func, select, text
from sqlalchemy.exc import IntegrityError
from test_loans import anyio_backend as anyio_backend
from test_loans import api as api
from test_loans import change
from test_loans import owner as owner
from test_loans import sessions as sessions
from test_review_api import path, sign_in
from test_review_persistence import ReviewFixture, service
from test_review_persistence import review as review

from app.models import (
    AuditLog,
    KycCase,
    LoanApplication,
    LoanDecision,
    Notification,
    Permission,
    ReviewEvidenceRequest,
    Role,
    RolePermission,
)
from app.schemas.reviews import RecordReviewEvent
from app.services.mailbox import FileMailbox, MailDispatcher, _validate_payload
from app.services.review_evidence import ReviewEvidenceService
from app.services.review_evidence_domain import CancelEvidenceCommand, PublishEvidenceCommand

pytestmark = pytest.mark.anyio
PUBLIC = "Please provide a current synthetic income document."


def source(review: ReviewFixture, kind: str = "EVIDENCE_REQUEST") -> tuple[UUID, int]:
    with review.api.sessions() as session:
        auth, reviews = service(review, session)
        row = reviews.record_event(
            auth.authenticate(review.reviewer),
            review.command.application_id,
            review.command.expected_version,
            RecordReviewEvent.model_validate(
                {
                    "kind": kind,
                    "internal_text": "PRIVATE synthetic request reasoning.",
                    **(
                        {"requested_document_type": "INCOME_PROOF"}
                        if kind == "EVIDENCE_REQUEST"
                        else {}
                    ),
                }
            ),
        )
        session.commit()
        return row.id, row.next_version


def command(review: ReviewFixture, event_id: UUID, version: int) -> PublishEvidenceCommand:
    return PublishEvidenceCommand(
        application_id=review.command.application_id,
        source_event_id=event_id,
        expected_version=version,
        public_instruction=PUBLIC,
    )


async def publish(review: ReviewFixture) -> tuple[dict[str, Any], int]:
    event_id, version = source(review)
    await sign_in(review, "reviewer")
    reply = await change(
        review.api.client,
        "POST",
        path(review) + "/evidence-requests",
        {
            "source_event_id": str(event_id),
            "public_instruction": PUBLIC,
        },
        version,
    )
    assert reply.status_code == 201, reply.text
    assert reply.headers["etag"] == f'"{version + 1}"'
    assert reply.headers["cache-control"] == "no-store"
    return reply.json()["data"]["request"], version + 1


async def test_publish_owner_reads_and_mail_preserve_private_original_evidence(
    review: ReviewFixture,
) -> None:
    with review.api.sessions() as session:
        original = session.get(LoanDecision, review.command.prior_decision_id)
        assert original is not None
        before = json.dumps(original.snapshot, sort_keys=True)
        kyc = session.get(KycCase, review.command.application_id)
        assert kyc is not None
        revision = kyc.row_version
    request, version = await publish(review)
    assert set(request) == {
        "id",
        "document_type",
        "public_instruction",
        "status",
        "created_at",
        "expires_at",
        "cancelled_at",
    }
    assert request["status"] == "OPEN" and request["public_instruction"] == PUBLIC
    await sign_in(review, "owner")
    reply = await review.api.client.get(
        f"/api/v1/loans/{review.command.application_id}/evidence-requests"
    )
    assert reply.status_code == 200 and reply.headers["etag"] == f'"{version}"'
    assert reply.json()["data"]["items"] == [request]
    assert "PRIVATE" not in reply.text and "source_event_id" not in reply.text
    kyc_reply = await review.api.client.get(f"/api/v1/kyc/{review.command.application_id}/status")
    assert kyc_reply.status_code == 200
    assert not kyc_reply.json()["data"]["capabilities"]["can_upload"]
    assert not kyc_reply.json()["data"]["capabilities"]["can_verify"]
    with review.api.sessions() as session:
        original = session.get(LoanDecision, review.command.prior_decision_id)
        assert original is not None and json.dumps(original.snapshot, sort_keys=True) == before
        kyc = session.get(KycCase, review.command.application_id)
        assert kyc is not None and kyc.row_version == revision
        note = session.scalars(
            select(Notification).where(Notification.template == "REVIEW_EVIDENCE_REQUEST")
        ).one()
        assert note.status == "SENT" and note.payload_encrypted is None
        audit = session.scalars(
            select(AuditLog).where(AuditLog.event_name == "review.evidence_published")
        ).one()
        assert "PRIVATE" not in json.dumps(audit.details) and PUBLIC not in json.dumps(
            audit.details
        )
        capture = review.api.mailbox / f"{note.id}.eml"
        content = capture.read_text()
        assert "PRIVATE" not in content and "Token:" not in content
        assert "Additional synthetic evidence requested" in content


async def test_cancel_is_one_way_revision_bound_and_visible_to_owner(review: ReviewFixture) -> None:
    request, version = await publish(review)
    url = path(review) + f"/evidence-requests/{request['id']}/cancel"
    assert (await change(review.api.client, "POST", url, {}, version - 1)).status_code == 409
    reply = await change(review.api.client, "POST", url, {}, version)
    assert reply.status_code == 200 and reply.headers["etag"] == f'"{version + 1}"'
    cancelled = reply.json()["data"]["request"]
    assert cancelled["status"] == "CANCELLED"
    repeat = await change(review.api.client, "POST", url, {}, version + 1)
    assert repeat.status_code == 200 and repeat.json()["data"]["request"] == cancelled
    assert repeat.headers["etag"] == reply.headers["etag"]
    assert (await change(review.api.client, "POST", url, {}, version)).status_code == 409
    await sign_in(review, "owner")
    read = await review.api.client.get(
        f"/api/v1/loans/{review.command.application_id}/evidence-requests"
    )
    assert read.json()["data"]["items"] == [cancelled]
    with review.api.sessions() as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.event_name == "review.evidence_cancelled")
            )
            == 1
        )


@pytest.mark.parametrize(
    "role", ["APPLICANT", "LOAN_OFFICER", "RISK_ANALYST", "QA_ENGINEER", "admin"]
)
async def test_unassigned_roles_cannot_publish_or_read_staff_requests(
    review: ReviewFixture, role: str
) -> None:
    event_id, version = source(review)
    await sign_in(review, role)
    url = path(review) + "/evidence-requests"
    expected = 404 if role in {"LOAN_OFFICER", "RISK_ANALYST"} else 403
    assert (await review.api.client.get(url)).status_code == expected
    denied = await change(
        review.api.client,
        "POST",
        url,
        {
            "source_event_id": str(event_id),
            "public_instruction": PUBLIC,
        },
        version,
    )
    assert denied.status_code == expected and "PRIVATE" not in denied.text


async def test_other_applicant_gets_masked_missing_and_durable_denial(
    review: ReviewFixture,
) -> None:
    await publish(review)
    await sign_in(review, "APPLICANT")
    for identifier in (review.command.application_id, uuid4()):
        reply = await review.api.client.get(f"/api/v1/loans/{identifier}/evidence-requests")
        assert reply.status_code == 404 and "PRIVATE" not in reply.text and PUBLIC not in reply.text
    with review.api.sessions() as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.event_name == "review_evidence.access_denied")
            )
            == 2
        )


@pytest.mark.parametrize(
    "values",
    [
        {"public_instruction": "too short"},
        {"public_instruction": PUBLIC + "\n"},
        {"valid_for_hours": True},
        {"valid_for_hours": 0},
        {"valid_for_hours": 169},
        {"valid_for_hours": "72"},
        {"document_type": "MOCK_PAN"},
        {"publisher_id": str(uuid4())},
        {"expires_at": "2030-01-01"},
        {"internal_text": "PRIVATE forbidden body field"},
    ],
)
async def test_strict_http_publication_rejects_spoofing_without_echo(
    review: ReviewFixture, values: dict[str, object]
) -> None:
    event_id, version = source(review)
    await sign_in(review, "reviewer")
    reply = await change(
        review.api.client,
        "POST",
        path(review) + "/evidence-requests",
        {
            "source_event_id": str(event_id),
            "public_instruction": PUBLIC,
            **values,
        },
        version,
    )
    assert reply.status_code == 422 and PUBLIC not in reply.text and "PRIVATE" not in reply.text


async def test_bound_csrf_revision_and_pagination_are_required(review: ReviewFixture) -> None:
    event_id, version = source(review)
    await sign_in(review, "reviewer")
    url = path(review) + "/evidence-requests"
    payload: dict[str, object] = {"source_event_id": str(event_id), "public_instruction": PUBLIC}
    assert (await review.api.client.post(url, json=payload)).status_code == 403
    assert (await change(review.api.client, "POST", url, payload)).status_code == 428
    assert (await change(review.api.client, "POST", url, payload, 0)).status_code == 422
    assert (await change(review.api.client, "POST", url, payload, version - 1)).status_code == 409
    assert (await review.api.client.get(url + "?page_size=101")).status_code == 422
    assert (await review.api.client.get(url + "?page=0")).status_code == 422


async def test_wrong_source_and_duplicate_publication_do_not_advance(review: ReviewFixture) -> None:
    event_id, version = source(review, "COMMENT")
    await sign_in(review, "reviewer")
    url = path(review) + "/evidence-requests"
    assert (
        await change(
            review.api.client,
            "POST",
            url,
            {
                "source_event_id": str(event_id),
                "public_instruction": PUBLIC,
            },
            version,
        )
    ).status_code == 409
    assert (
        await change(
            review.api.client,
            "POST",
            url,
            {
                "source_event_id": str(uuid4()),
                "public_instruction": PUBLIC,
            },
            version,
        )
    ).status_code == 404


async def test_duplicate_source_conflicts_even_with_fresh_revision(review: ReviewFixture) -> None:
    event_id, version = source(review)
    await sign_in(review, "reviewer")
    payload: dict[str, object] = {"source_event_id": str(event_id), "public_instruction": PUBLIC}
    url = path(review) + "/evidence-requests"
    assert (await change(review.api.client, "POST", url, payload, version)).status_code == 201
    assert (await change(review.api.client, "POST", url, payload, version + 1)).status_code == 409
    with review.api.sessions() as session:
        assert session.scalar(select(func.count()).select_from(ReviewEvidenceRequest)) == 1
        loan = session.get(LoanApplication, review.command.application_id)
        assert loan and loan.row_version == version + 1


@pytest.mark.parametrize("closed", [False, True])
async def test_owner_reads_derived_expired_or_closed_state(
    review: ReviewFixture, closed: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    request, version = await publish(review)
    with review.api.sessions() as session:
        row = session.get(ReviewEvidenceRequest, UUID(request["id"]))
        assert row is not None
        future = row.expires_at + timedelta(seconds=1)
    if closed:
        await sign_in(review, "owner")
        assert (
            await change(
                review.api.client,
                "POST",
                f"/api/v1/loans/{review.command.application_id}/withdraw",
                {"reason": "Synthetic applicant withdrawal"},
                version,
            )
        ).status_code == 200
    from app.services.reviews import ReviewService

    monkeypatch.setattr(ReviewService, "_now", lambda self: future)
    await sign_in(review, "owner")
    reply = await review.api.client.get(
        f"/api/v1/loans/{review.command.application_id}/evidence-requests"
    )
    assert reply.json()["data"]["items"][0]["status"] == ("CLOSED" if closed else "EXPIRED")


async def test_failed_audit_rolls_back_request_revision_and_intent(review: ReviewFixture) -> None:
    event_id, version = source(review)

    def fail(mapper: Any, connection: Any, target: AuditLog) -> None:
        if target.event_name == "review.evidence_published":
            raise RuntimeError("injected publication audit failure")

    event.listen(AuditLog, "before_insert", fail)
    try:
        with review.api.sessions() as session:
            auth, _ = service(review, session)
            with pytest.raises(RuntimeError, match="injected publication"):
                ReviewEvidenceService(auth, uuid4().hex).publish(
                    auth.authenticate(review.reviewer), command(review, event_id, version)
                )
            session.rollback()
    finally:
        event.remove(AuditLog, "before_insert", fail)
    with review.api.sessions() as session:
        assert session.scalar(select(func.count()).select_from(ReviewEvidenceRequest)) == 0
        assert (
            session.scalar(
                select(func.count())
                .select_from(Notification)
                .where(Notification.template == "REVIEW_EVIDENCE_REQUEST")
            )
            == 0
        )
        loan = session.get(LoanApplication, review.command.application_id)
        assert loan and loan.row_version == version


async def test_pending_mail_cancellation_clears_payload_and_prevents_delivery(
    review: ReviewFixture, tmp_path: Path
) -> None:
    event_id, version = source(review)
    with review.api.sessions() as session:
        auth, _ = service(review, session)
        evidence = ReviewEvidenceService(auth, uuid4().hex)
        actor = auth.authenticate(review.reviewer)
        published = evidence.publish(actor, command(review, event_id, version))
        session.commit()
        note_id = auth.notification_ids[0]
        result = published["request"]
        assert isinstance(result, dict)
        evidence.cancel(
            actor,
            CancelEvidenceCommand(
                application_id=review.command.application_id,
                request_id=UUID(result["id"]),
                expected_version=version + 1,
            ),
        )
        session.commit()
        note = session.get(Notification, note_id)
        assert note and note.status == "FAILED" and note.payload_encrypted is None
        assert note.last_error_code == "REQUEST_CANCELLED"
    dispatcher = MailDispatcher(
        review.api.sessions, review.api.configuration, FileMailbox(tmp_path)
    )
    assert not dispatcher.send(note_id, force=True)
    assert not list(tmp_path.glob("*.eml"))


async def test_local_failure_retries_once_without_duplicate_or_private_mail(
    review: ReviewFixture, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    event_id, version = source(review)
    with review.api.sessions() as session:
        auth, _ = service(review, session)
        ReviewEvidenceService(auth, uuid4().hex).publish(
            auth.authenticate(review.reviewer), command(review, event_id, version)
        )
        session.commit()
        note_id = auth.notification_ids[0]
    mailbox = FileMailbox(tmp_path)
    dispatcher = MailDispatcher(review.api.sessions, review.api.configuration, mailbox)

    def fail(*args: object, **kwargs: object) -> Path:
        raise OSError("Synthetic local capture failure")

    with monkeypatch.context() as patch:
        patch.setattr(mailbox, "deliver", fail)
        assert not dispatcher.send(note_id)
    with review.api.sessions() as session:
        note = session.get(Notification, note_id)
        assert note and note.status == "PENDING" and note.payload_encrypted
        assert PUBLIC not in note.payload_encrypted
    assert dispatcher.send(note_id, force=True)
    assert not dispatcher.send(note_id, force=True)
    files = list(tmp_path.glob("*.eml"))
    assert len(files) == 1 and "PRIVATE" not in files[0].read_text()


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE review_evidence_requests "
        "SET public_instruction='Forbidden changed public instruction'",
        "UPDATE review_evidence_requests SET expires_at=expires_at+interval '1 hour'",
        "UPDATE review_evidence_requests SET document_type='MOCK_PAN'",
    ],
)
async def test_owner_cannot_mutate_published_request_fields(
    review: ReviewFixture, sql: str
) -> None:
    await publish(review)
    with review.api.sessions() as session:
        with pytest.raises(IntegrityError):
            session.execute(text(sql))
        session.rollback()


async def test_database_binds_source_category_and_unique_publication(review: ReviewFixture) -> None:
    await publish(review)
    with review.api.sessions() as session:
        row = session.scalars(select(ReviewEvidenceRequest)).one()
        values = {
            name: getattr(row, name)
            for name in (
                "application_id",
                "source_event_id",
                "publisher_id",
                "document_type",
                "public_instruction",
                "created_at",
                "expires_at",
            )
        }
        for changes in ({}, {"document_type": "MOCK_PAN"}):
            with pytest.raises(IntegrityError), session.begin_nested():
                session.add(ReviewEvidenceRequest(id=uuid4(), **(values | changes)))
                session.flush()


async def test_database_rejects_wrong_category_for_unpublished_source(
    review: ReviewFixture,
) -> None:
    event_id, version = source(review)
    with review.api.sessions() as session:
        auth, reviews = service(review, session)
        actor = auth.authenticate(review.reviewer)
        now = reviews._now()
        with (
            pytest.raises(IntegrityError, match="fk_review_evidence_requests_source"),
            session.begin_nested(),
        ):
            session.add(
                ReviewEvidenceRequest(
                    id=uuid4(),
                    application_id=review.command.application_id,
                    source_event_id=event_id,
                    publisher_id=actor.user_id,
                    document_type="MOCK_PAN",
                    public_instruction=PUBLIC,
                    created_at=now,
                    expires_at=now + timedelta(hours=72),
                )
            )
            session.flush()


@pytest.mark.parametrize("permission", ["review:read_assigned", "review:comment_assigned"])
async def test_publication_rechecks_each_live_permission(
    review: ReviewFixture, permission: str
) -> None:
    event_id, version = source(review)
    await sign_in(review, "reviewer")
    with review.api.sessions() as session:
        role_id = session.scalars(select(Role.id).where(Role.code == "LOAN_OFFICER")).one()
        permission_id = session.scalars(
            select(Permission.id).where(Permission.code == permission)
        ).one()
        session.execute(
            delete(RolePermission).where(
                RolePermission.role_id == role_id,
                RolePermission.permission_id == permission_id,
            )
        )
        session.commit()
    reply = await change(
        review.api.client,
        "POST",
        path(review) + "/evidence-requests",
        {
            "source_event_id": str(event_id),
            "public_instruction": PUBLIC,
        },
        version,
    )
    assert reply.status_code == 403
    with review.api.sessions() as session:
        assert session.scalar(select(func.count()).select_from(ReviewEvidenceRequest)) == 0


async def test_cancellation_audit_failure_restores_request_revision_and_pending_mail(
    review: ReviewFixture,
) -> None:
    event_id, version = source(review)
    with review.api.sessions() as session:
        auth, _ = service(review, session)
        evidence = ReviewEvidenceService(auth, uuid4().hex)
        evidence.publish(auth.authenticate(review.reviewer), command(review, event_id, version))
        session.commit()
        row = session.scalars(select(ReviewEvidenceRequest)).one()
        request_id = row.id
        note_id = auth.notification_ids[0]

    def fail(mapper: Any, connection: Any, target: AuditLog) -> None:
        if target.event_name == "review.evidence_cancelled":
            raise RuntimeError("injected cancellation audit failure")

    event.listen(AuditLog, "before_insert", fail)
    try:
        with review.api.sessions() as session:
            auth, _ = service(review, session)
            with pytest.raises(RuntimeError, match="injected cancellation"):
                ReviewEvidenceService(auth, uuid4().hex).cancel(
                    auth.authenticate(review.reviewer),
                    CancelEvidenceCommand(
                        application_id=review.command.application_id,
                        request_id=request_id,
                        expected_version=version + 1,
                    ),
                )
            session.rollback()
    finally:
        event.remove(AuditLog, "before_insert", fail)
    with review.api.sessions() as session:
        stored = session.get(ReviewEvidenceRequest, request_id)
        assert stored and stored.cancelled_at is None and stored.cancelled_by is None
        loan = session.get(LoanApplication, review.command.application_id)
        assert loan and loan.row_version == version + 1
        note = session.get(Notification, note_id)
        assert note and note.status == "PENDING" and note.payload_encrypted is not None


@pytest.mark.parametrize(
    "field,value",
    [
        ("document_type", "REAL_PASSPORT"),
        ("public_instruction", PUBLIC + "\n"),
        ("publisher_id", str(uuid4())),
        ("request_id", "bad-id"),
    ],
)
def test_mail_payload_has_closed_public_shape(field: str, value: str) -> None:
    payload = {
        "purpose": "REVIEW_EVIDENCE_REQUEST",
        "application_id": str(uuid4()),
        "request_id": str(uuid4()),
        "document_type": "INCOME_PROOF",
        "public_instruction": PUBLIC,
        "expires_at": "2026-12-30T12:00:00+00:00",
    }
    with pytest.raises(ValueError):
        _validate_payload(payload | {field: value}, "REVIEW_EVIDENCE_REQUEST")
