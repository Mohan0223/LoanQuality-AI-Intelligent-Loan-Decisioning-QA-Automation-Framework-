"""Independent committed PostgreSQL sessions serialize review authority and outcomes."""

import secrets
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from threading import Barrier, Event
from time import monotonic
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, delete, func, select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session
from test_authentication import _runtime_url
from test_decision_concurrency import prepare, start
from test_kyc_concurrency import Race
from test_kyc_concurrency import race as race

from app.models import (
    AuditLog,
    AuthRateLimit,
    LoanApplication,
    LoanDecision,
    MockProviderControl,
    Notification,
    RefreshToken,
    ReviewAssignment,
    ReviewEvent,
    ReviewEvidenceAcceptance,
    ReviewEvidenceSubmission,
    ReviewEvidenceVerification,
    ReviewOverrideGrant,
    ReviewResolution,
    Role,
    SessionFamily,
    User,
    UserRole,
)
from app.schemas.loans import LoanWithdraw
from app.services.authentication import AuthError, AuthService
from app.services.loans import LoanService
from app.services.manual_review import ResolutionCommand
from app.services.reviews import ReviewService


@dataclass
class CommittedReview:
    race: Race = field(repr=False)
    command: ResolutionCommand
    admin_token: str = field(repr=False)
    grant_id: UUID

    def auth(self, session: Session) -> AuthService:
        return AuthService(session, self.race.auth, self.race.security)


@pytest.fixture
def committed(race: Race) -> Iterator[CommittedReview]:
    admin_id, email = uuid4(), f"review-admin-{uuid4().hex}@example.test"
    password = secrets.token_urlsafe(24)
    app = race.owners[0][2]
    try:
        prepare(race)
        with race.sessions() as session, session.begin():
            session.add(
                MockProviderControl(
                    application_id=app,
                    provider_kind="CREDIT",
                    scenario="SUCCESS",
                    facts={"verified_credit_score": 650},
                )
            )
        assert start(race, 0, uuid4().hex).payload["status"] == "MANUAL_REVIEW"
        with race.sessions() as session, session.begin():
            session.execute(delete(UserRole).where(UserRole.user_id == race.owners[1][0]))
            officer = session.scalars(select(Role.id).where(Role.code == "LOAN_OFFICER")).one()
            admin_role = session.scalars(select(Role.id).where(Role.code == "ADMINISTRATOR")).one()
            session.add(UserRole(user_id=race.owners[1][0], role_id=officer))
            session.add(
                User(
                    id=admin_id,
                    email=email,
                    full_name="Synthetic review administrator",
                    password_hash=race.security.hash_password(password),
                    is_active=True,
                    email_verified=True,
                )
            )
            session.flush()
            session.add(UserRole(user_id=admin_id, role_id=admin_role))
        with race.sessions() as session, session.begin():
            auth = AuthService(session, race.auth, race.security)
            token = auth.login(email, password, "", uuid4().hex).access_token
            admin = auth.authenticate(token)
            reviews = ReviewService(auth, uuid4().hex)
            reviews.assign(admin, app, race.owners[1][0])
            grant = reviews.grant_override(admin, app, race.owners[1][0])
            decision = session.scalars(
                select(LoanDecision).where(LoanDecision.application_id == app)
            ).one()
            loan = session.get(LoanApplication, app)
            assert loan
            cmd = ResolutionCommand(
                application_id=app,
                prior_decision_id=decision.id,
                policy_id=decision.policy_id,
                expected_version=loan.row_version,
                outcome="APPROVED",
                internal_reason="Synthetic committed race evidence reviewed.",
            )
        yield CommittedReview(race, cmd, token, grant.id)
    finally:
        # Only this generated application/admin; maintenance owner cleanup is not a runtime API.
        with race.sessions() as session, session.begin():
            from app.models import ReviewEvidenceRequest

            for table in (
                ReviewEvidenceRequest,
                ReviewEvidenceAcceptance,
                ReviewEvidenceVerification,
                ReviewEvidenceSubmission,
                ReviewEvent,
                ReviewResolution,
                ReviewOverrideGrant,
                ReviewAssignment,
            ):
                session.execute(delete(table).where(table.application_id == app))
            session.execute(delete(AuditLog).where(AuditLog.actor_id == admin_id))
            families = select(SessionFamily.id).where(SessionFamily.user_id == admin_id)
            session.execute(delete(RefreshToken).where(RefreshToken.token_family_id.in_(families)))
            session.execute(delete(SessionFamily).where(SessionFamily.user_id == admin_id))
            session.execute(delete(UserRole).where(UserRole.user_id == admin_id))
            session.execute(delete(User).where(User.id == admin_id, User.email == email))
            session.execute(
                delete(AuthRateLimit).where(
                    AuthRateLimit.bucket_key == race.security.rate_bucket("login:identity", email)
                )
            )


def resolve(
    fixture: CommittedReview, ready: Barrier | None = None, pid: list[int] | None = None
) -> str:
    with fixture.race.sessions() as session:
        auth = fixture.auth(session)
        actor = auth.authenticate(fixture.race.owners[1][1])
        if pid is not None:
            pid.append(session.scalars(select(func.pg_backend_pid())).one())
        if ready:
            ready.wait(timeout=5)
        try:
            ReviewService(auth, uuid4().hex).resolve(actor, fixture.command)
            session.commit()
            return "resolved"
        except AuthError as error:
            session.rollback()
            return error.code


def wait_for_database_lock(fixture: CommittedReview, pid: list[int]) -> None:
    deadline = monotonic() + 5
    with fixture.race.sessions() as session:
        while monotonic() < deadline:
            if pid and session.scalar(
                text("SELECT wait_event_type='Lock' FROM pg_stat_activity WHERE pid=:pid"),
                {"pid": pid[0]},
            ):
                return
            session.rollback()
            Event().wait(0.02)
    pytest.fail("Expected PostgreSQL lock wait was not observed.")


def assert_no_resolution(fixture: CommittedReview) -> None:
    with fixture.race.sessions() as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(ReviewResolution)
                .where(ReviewResolution.application_id == fixture.command.application_id)
            )
            == 0
        )
        assert (
            session.scalar(
                select(func.count())
                .select_from(Notification)
                .where(
                    Notification.user_id == fixture.race.owners[0][0],
                    Notification.template == "REVIEW_OUTCOME",
                )
            )
            == 0
        )


def test_two_committed_resolutions_have_one_winner(committed: CommittedReview) -> None:
    ready = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as workers:
        attempts = [workers.submit(resolve, committed, ready) for _ in range(2)]
        assert sorted(item.result(timeout=10) for item in attempts) == [
            "resolved",
            "review_state_conflict",
        ]
    with committed.race.sessions() as session:
        assert session.scalar(select(func.count()).select_from(ReviewResolution)) == 1
        assert session.scalar(select(func.count()).select_from(Notification)) == 1
        assert (
            session.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.event_name == "review.resolved")
            )
            == 1
        )


@pytest.mark.parametrize("action", ["revocation", "withdrawal", "reassignment"])
def test_authority_or_withdrawal_committed_before_waiter_blocks_resolution(
    committed: CommittedReview, action: str
) -> None:
    fixture = committed
    with fixture.race.sessions() as writer, ThreadPoolExecutor(max_workers=1) as workers:
        auth = fixture.auth(writer)
        if action == "withdrawal":
            owner = auth.authenticate(fixture.race.owners[0][1])
            LoanService(auth).withdraw(
                owner,
                fixture.command.application_id,
                LoanWithdraw(reason="Synthetic applicant withdrew before review."),
                fixture.command.expected_version,
                uuid4().hex,
            )
        elif action == "reassignment":
            # Give this test's administrator an Officer role before explicit reassignment.
            admin = auth.authenticate(fixture.admin_token)
            role = writer.scalars(select(Role.id).where(Role.code == "LOAN_OFFICER")).one()
            writer.add(UserRole(user_id=admin.user_id, role_id=role))
            writer.flush()
            ReviewService(auth, uuid4().hex).assign(
                admin, fixture.command.application_id, admin.user_id, replace=True
            )
        else:
            ReviewService(auth, uuid4().hex).revoke_override(
                auth.authenticate(fixture.admin_token),
                fixture.command.application_id,
                fixture.grant_id,
            )
        pid: list[int] = []
        future = workers.submit(resolve, fixture, None, pid)
        try:
            wait_for_database_lock(fixture, pid)
        finally:
            writer.commit()
        expected = {
            "withdrawal": "review_state_conflict",
            "revocation": "override_grant_required",
            "reassignment": "not_found",
        }[action]
        assert future.result(timeout=8) == expected
    assert_no_resolution(fixture)


def test_resolution_commits_through_the_restricted_runtime_role(committed: CommittedReview) -> None:
    engine = create_engine(_runtime_url().get_secret_value(), hide_parameters=True)
    try:
        with Session(engine) as session:
            auth = committed.auth(session)
            reviews = ReviewService(auth, uuid4().hex)
            plan = reviews.resolve(
                auth.authenticate(committed.race.owners[1][1]), committed.command
            )
            session.commit()
            assert plan.outcome == "APPROVED"
            for statement in (
                "UPDATE review_resolutions SET internal_reason='Attempted runtime alteration'",
                "DELETE FROM review_resolutions",
                "UPDATE review_override_grants SET expires_at=expires_at+interval '1 hour'",
            ):
                with pytest.raises(ProgrammingError):
                    session.execute(text(statement))
                session.rollback()
    finally:
        engine.dispose()


def test_grant_expiring_during_real_loan_lock_wait_is_rejected(committed: CommittedReview) -> None:
    fixture = committed
    with fixture.race.sessions() as session, session.begin():
        auth = fixture.auth(session)
        reviews = ReviewService(auth, uuid4().hex)
        admin = auth.authenticate(fixture.admin_token)
        reviews.revoke_override(admin, fixture.command.application_id, fixture.grant_id)
        now = reviews._now()
        expires = now + timedelta(seconds=1)
        session.add(
            ReviewOverrideGrant(
                application_id=fixture.command.application_id,
                reviewer_id=fixture.race.owners[1][0],
                granted_by=admin.user_id,
                starts_at=now,
                expires_at=expires,
            )
        )
    with fixture.race.sessions() as writer, ThreadPoolExecutor(max_workers=1) as workers:
        writer.execute(
            select(LoanApplication)
            .where(LoanApplication.id == fixture.command.application_id)
            .with_for_update()
        )
        pid: list[int] = []
        future = workers.submit(resolve, fixture, None, pid)
        try:
            wait_for_database_lock(fixture, pid)
            while True:
                current = writer.scalars(select(func.clock_timestamp())).one()
                assert isinstance(current, datetime)
                if current >= expires:
                    break
                Event().wait(0.03)
        finally:
            writer.commit()
        assert future.result(timeout=8) == "override_grant_required"
    assert_no_resolution(fixture)


def test_conditional_concurrent_grant_reissue_has_one_winner(committed: CommittedReview) -> None:
    ready = Barrier(2)

    def issue() -> str:
        with committed.race.sessions() as session:
            auth = committed.auth(session)
            actor = auth.authenticate(committed.admin_token)
            ready.wait(timeout=5)
            try:
                ReviewService(auth, uuid4().hex).grant_override(
                    actor,
                    committed.command.application_id,
                    committed.race.owners[1][0],
                    expected_grant_id=committed.grant_id,
                    check_grant=True,
                )
                session.commit()
                return "granted"
            except AuthError as error:
                session.rollback()
                return error.code

    with ThreadPoolExecutor(max_workers=2) as workers:
        attempts = [workers.submit(issue) for _ in range(2)]
        assert sorted(item.result(timeout=10) for item in attempts) == [
            "granted",
            "review_configuration_conflict",
        ]
    with committed.race.sessions() as session:
        assert session.scalar(select(func.count()).select_from(ReviewOverrideGrant)) == 2
        assert (
            session.scalar(
                select(func.count())
                .select_from(ReviewOverrideGrant)
                .where(ReviewOverrideGrant.revoked_at.is_(None))
            )
            == 1
        )
