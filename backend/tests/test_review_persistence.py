"""PostgreSQL resolution, grants, rollback and private local notification contracts."""

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from test_authentication import PASSWORD, AuthAPI, fixture_user
from test_decision_api import control, ready, submit
from test_loans import anyio_backend as anyio_backend
from test_loans import api as api
from test_loans import owner as owner
from test_loans import sessions as sessions

from app.core.security import Security
from app.models import (
    ApplicationStatusHistory,
    AuditLog,
    KycCase,
    KycDocument,
    LoanApplication,
    LoanDecision,
    Notification,
    ReviewOverrideGrant,
    ReviewResolution,
    User,
)
from app.services.authentication import AuthError, AuthService
from app.services.mailbox import FileMailbox, MailDispatcher
from app.services.manual_review import ResolutionCommand
from app.services.reviews import ReviewService

pytestmark = pytest.mark.anyio


@dataclass
class ReviewFixture:
    api: AuthAPI
    command: ResolutionCommand
    reviewer: str = field(repr=False)
    admin: str = field(repr=False)
    grant_id: UUID


@pytest.fixture
async def review(owner: AuthAPI) -> ReviewFixture:
    loan = await ready(owner)
    control(owner, str(loan["id"]), "CREDIT", facts={"verified_credit_score": 650})
    reply = await submit(owner, loan)
    assert reply.status_code == 200 and reply.json()["data"]["status"] == "MANUAL_REVIEW"
    reviewer_id, reviewer_email = fixture_user(owner, "LOAN_OFFICER")
    _, admin_email = fixture_user(owner, "ADMINISTRATOR")
    with owner.sessions() as session:
        auth = AuthService(session, owner.configuration, Security(owner.configuration))
        reviewer = auth.login(reviewer_email, PASSWORD, "", uuid4().hex).access_token
        admin = auth.login(admin_email, PASSWORD, "", uuid4().hex).access_token
        service = ReviewService(auth, uuid4().hex)
        service.assign(auth.authenticate(admin), UUID(str(loan["id"])), reviewer_id)
        grant = service.grant_override(auth.authenticate(admin), UUID(str(loan["id"])), reviewer_id)
        decision = session.scalars(select(LoanDecision)).one()
        command = ResolutionCommand(
            application_id=decision.application_id,
            prior_decision_id=decision.id,
            policy_id=decision.policy_id,
            expected_version=reply.json()["data"]["row_version"],
            outcome="APPROVED",
            internal_reason="PRIVATE synthetic evidence reviewed by assigned officer.",
        )
        session.commit()
        return ReviewFixture(owner, command, reviewer, admin, grant.id)


def service(fixture: ReviewFixture, session: Session) -> tuple[AuthService, ReviewService]:
    auth = AuthService(session, fixture.api.configuration, Security(fixture.api.configuration))
    return auth, ReviewService(auth, uuid4().hex)


@pytest.mark.parametrize("outcome", ["APPROVED", "REJECTED"])
async def test_resolution_is_atomic_preserves_original_and_local_mail_is_public(
    review: ReviewFixture, outcome: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    command = ResolutionCommand.model_validate(review.command.model_dump() | {"outcome": outcome})
    with review.api.sessions() as session:
        original = session.get(LoanDecision, command.prior_decision_id)
        assert original is not None
        original_snapshot = json.dumps(original.snapshot, sort_keys=True)
        auth, reviews = service(review, session)
        plan = reviews.resolve(auth.authenticate(review.reviewer), command)
        session.commit()
        assert session.get(LoanApplication, command.application_id).status == outcome  # type: ignore[union-attr]
        assert json.dumps(original.snapshot, sort_keys=True) == original_snapshot
        assert original.outcome == "MANUAL_REVIEW"
        resolution = session.scalars(select(ReviewResolution)).one()
        assert (
            resolution.prior_decision_id == original.id and resolution.grant_id == review.grant_id
        )
        assert (resolution.previous_version, resolution.next_version) == (
            command.expected_version,
            command.expected_version + 1,
        )
        history = session.scalars(
            select(ApplicationStatusHistory).where(
                ApplicationStatusHistory.reason_code == plan.public_reason_code
            )
        ).one()
        audit = session.scalars(
            select(AuditLog).where(AuditLog.event_name == "review.resolved")
        ).one()
        assert history.reason_text is None and "PRIVATE" not in json.dumps(audit.details)
        note = session.scalars(
            select(Notification).where(Notification.template == "REVIEW_OUTCOME")
        ).one()
        note_id = note.id
        assert note.payload_encrypted and "PRIVATE" not in note.payload_encrypted
    mailbox = FileMailbox(tmp_path)
    dispatcher = MailDispatcher(review.api.sessions, review.api.configuration, mailbox)
    if outcome == "REJECTED":

        def unavailable(*args: object, **kwargs: object) -> Path:
            raise OSError("Synthetic local mailbox failure")

        with monkeypatch.context() as patch:
            patch.setattr(mailbox, "deliver", unavailable)
            assert not dispatcher.send(note_id)
        with review.api.sessions() as session:
            pending = session.get(Notification, note_id)
            assert pending and pending.status == "PENDING" and pending.attempts == 1
            assert session.scalar(select(func.count()).select_from(ReviewResolution)) == 1
    assert dispatcher.send(note_id, force=True)
    assert not dispatcher.send(note_id)
    files = list(tmp_path.glob("*.eml"))
    assert len(files) == 1
    body = files[0].read_text()
    assert outcome in body and "PRIVATE" not in body and "Token:" not in body
    with review.api.sessions() as session:
        delivered = session.get(Notification, note_id)
        assert delivered and delivered.status == "SENT" and delivered.payload_encrypted is None
        auth, reviews = service(review, session)
        with pytest.raises(AuthError, match="current authority and evidence") as conflict:
            reviews.resolve(auth.authenticate(review.reviewer), command)
        assert conflict.value.code == "review_state_conflict"
        session.rollback()
        assert session.scalar(select(func.count()).select_from(ReviewResolution)) == 1


async def test_failed_audit_insert_rolls_back_all_resolution_effects(review: ReviewFixture) -> None:
    with review.api.sessions() as session:
        before = session.scalar(select(func.count()).select_from(ApplicationStatusHistory))

        def fail_audit(mapper: Any, connection: Any, target: AuditLog) -> None:
            if target.event_name == "review.resolved":
                raise RuntimeError("injected audit failure")

        event.listen(AuditLog, "before_insert", fail_audit)
        try:
            auth, reviews = service(review, session)
            with pytest.raises(RuntimeError, match="injected audit failure"):
                reviews.resolve(auth.authenticate(review.reviewer), review.command)
            session.rollback()
        finally:
            event.remove(AuditLog, "before_insert", fail_audit)
        loan = session.get(LoanApplication, review.command.application_id)
        assert (
            loan
            and loan.status == "MANUAL_REVIEW"
            and loan.row_version == review.command.expected_version
        )
        assert session.scalar(select(func.count()).select_from(ReviewResolution)) == 0
        assert (
            session.scalar(
                select(func.count())
                .select_from(Notification)
                .where(Notification.template == "REVIEW_OUTCOME")
            )
            == 0
        )
        assert session.scalar(select(func.count()).select_from(ApplicationStatusHistory)) == before


@pytest.mark.parametrize(
    "change", ["revoked", "expired", "stale", "disabled", "purged", "kyc_changed"]
)
async def test_live_grant_state_and_kyc_changes_prevent_approval(
    review: ReviewFixture, change: str
) -> None:
    with review.api.sessions() as session:
        if change == "revoked":
            auth, reviews = service(review, session)
            reviews.revoke_override(
                auth.authenticate(review.admin), review.command.application_id, review.grant_id
            )
        if change == "stale":
            loan = session.get(LoanApplication, review.command.application_id)
            assert loan
            loan.row_version += 1
        if change == "disabled":
            grant = session.get(ReviewOverrideGrant, review.grant_id)
            assert grant
            user = session.get(User, grant.reviewer_id)
            assert user
            user.is_active = False
        if change == "purged":
            doc = session.scalars(select(KycDocument).limit(1)).one()
            doc.encrypted_content = None
            doc.purged_at = datetime.now(UTC)
        if change == "kyc_changed":
            case = session.get(KycCase, review.command.application_id)
            assert case
            case.row_version += 1
        session.commit()
        auth, reviews = service(review, session)
        if change == "expired":
            grant = session.get(ReviewOverrideGrant, review.grant_id)
            assert grant
            # Domain clock seam only; actual lock-wait clock is tested separately.
            reviews._now = lambda: grant.expires_at  # type: ignore[method-assign]
        with pytest.raises(AuthError):
            reviews.resolve(auth.authenticate(review.reviewer), review.command)
        session.rollback()
        assert session.scalar(select(func.count()).select_from(ReviewResolution)) == 0


async def test_grant_reissue_revokes_previous_and_original_grants_cannot_be_edited(
    review: ReviewFixture,
) -> None:
    with review.api.sessions() as session:
        auth, reviews = service(review, session)
        old = session.get(ReviewOverrideGrant, review.grant_id)
        assert old
        new = reviews.grant_override(
            auth.authenticate(review.admin), review.command.application_id, old.reviewer_id
        )
        session.commit()
        session.refresh(old)
        assert new.id != old.id and old.revoked_at is not None
        with session.begin_nested(), pytest.raises(IntegrityError):
            old.expires_at += timedelta(hours=1)
            session.flush()
        session.expire_all()
        auth, reviews = service(review, session)
        reviews.resolve(auth.authenticate(review.reviewer), review.command)
        session.commit()
        resolution = session.scalars(select(ReviewResolution)).one()
        with session.begin_nested(), pytest.raises(IntegrityError):
            resolution.internal_reason = "Changed immutable synthetic reason"
            session.flush()


async def test_runtime_review_privileges_are_bounded(review: ReviewFixture) -> None:
    with review.api.sessions() as session:
        for table in ("review_assignments", "review_override_grants", "review_resolutions"):
            assert session.scalar(
                text("SELECT has_table_privilege(:role,:table,:priv)"),
                {"role": "loanquality_test_runtime", "table": table, "priv": "SELECT"},
            )
            assert not session.scalar(
                text("SELECT has_table_privilege(:role,:table,:priv)"),
                {"role": "loanquality_test_runtime", "table": table, "priv": "DELETE"},
            )
        assert not session.scalar(
            text(
                "SELECT has_table_privilege("
                "'loanquality_test_runtime','review_resolutions','UPDATE')"
            )
        )
        assert not session.scalar(
            text(
                "SELECT has_column_privilege('loanquality_test_runtime',"
                "'review_override_grants','expires_at','UPDATE')"
            )
        )
        assert session.scalar(
            text(
                "SELECT has_column_privilege('loanquality_test_runtime',"
                "'review_override_grants','revoked_at','UPDATE')"
            )
        )
