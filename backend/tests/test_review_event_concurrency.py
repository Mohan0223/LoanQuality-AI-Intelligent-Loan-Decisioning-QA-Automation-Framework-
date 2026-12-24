"""Committed event races use the same account/application locks as final resolution."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from sqlalchemy import func, select
from test_review_concurrency import CommittedReview, resolve
from test_review_concurrency import committed as committed
from test_review_concurrency import race as race

from app.models import LoanApplication, ReviewEvent, ReviewResolution
from app.schemas.reviews import RecordReviewEvent
from app.services.authentication import AuthError
from app.services.reviews import ReviewService


def record(fixture: CommittedReview, ready: Barrier) -> str:
    with fixture.race.sessions() as session:
        auth = fixture.auth(session)
        actor = auth.authenticate(fixture.race.owners[1][1])
        ready.wait(timeout=5)
        try:
            ReviewService(auth, uuid4().hex).record_event(
                actor,
                fixture.command.application_id,
                fixture.command.expected_version,
                RecordReviewEvent(
                    kind="COMMENT", internal_text="Synthetic concurrent private comment."
                ),
            )
            session.commit()
            return "event_recorded"
        except AuthError as error:
            session.rollback()
            return error.code


def test_two_events_at_one_revision_have_one_committed_winner(committed: CommittedReview) -> None:
    ready = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as workers:
        attempts = [workers.submit(record, committed, ready) for _ in range(2)]
        assert sorted(attempt.result(timeout=10) for attempt in attempts) == [
            "event_recorded",
            "review_state_conflict",
        ]
    with committed.race.sessions() as session:
        loan = session.get(LoanApplication, committed.command.application_id)
        assert loan and loan.status == "MANUAL_REVIEW"
        assert loan.row_version == committed.command.expected_version + 1
        assert session.scalar(select(func.count()).select_from(ReviewEvent)) == 1
        assert session.scalar(select(func.count()).select_from(ReviewResolution)) == 0


def test_event_and_resolution_at_same_revision_cannot_both_commit(
    committed: CommittedReview,
) -> None:
    ready = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as workers:
        note = workers.submit(record, committed, ready)
        resolution = workers.submit(resolve, committed, ready)
        results = sorted([note.result(timeout=10), resolution.result(timeout=10)])
        assert results in (
            ["event_recorded", "review_state_conflict"],
            ["resolved", "review_state_conflict"],
        )
    with committed.race.sessions() as session:
        events = session.scalar(select(func.count()).select_from(ReviewEvent)) or 0
        resolutions = session.scalar(select(func.count()).select_from(ReviewResolution)) or 0
        loan = session.get(LoanApplication, committed.command.application_id)
        assert events + resolutions == 1
        assert loan and loan.row_version == committed.command.expected_version + 1
        assert loan.status == ("MANUAL_REVIEW" if events else "APPROVED")
