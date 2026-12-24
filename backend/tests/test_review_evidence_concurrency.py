"""Committed request races and writes through the restricted runtime login."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session
from test_authentication import _runtime_url
from test_review_concurrency import CommittedReview, resolve
from test_review_concurrency import committed as committed
from test_review_concurrency import race as race

from app.models import LoanApplication, ReviewEvidenceRequest, ReviewResolution
from app.schemas.reviews import RecordReviewEvent
from app.services.authentication import AuthError
from app.services.manual_review import ResolutionCommand
from app.services.review_evidence import ReviewEvidenceService
from app.services.review_evidence_domain import CancelEvidenceCommand, PublishEvidenceCommand
from app.services.reviews import ReviewService


def source(fixture: CommittedReview) -> tuple[CommittedReview, UUID]:
    with fixture.race.sessions() as session:
        auth = fixture.auth(session)
        event = ReviewService(auth, uuid4().hex).record_event(
            auth.authenticate(fixture.race.owners[1][1]),
            fixture.command.application_id,
            fixture.command.expected_version,
            RecordReviewEvent(
                kind="EVIDENCE_REQUEST",
                internal_text="PRIVATE synthetic source context.",
                requested_document_type="INCOME_PROOF",
            ),
        )
        session.commit()
        command = ResolutionCommand.model_validate(
            fixture.command.model_dump() | {"expected_version": event.next_version}
        )
        return replace(fixture, command=command), event.id


def publish(fixture: CommittedReview, event_id: UUID, ready: Barrier | None = None) -> str:
    with fixture.race.sessions() as session:
        auth = fixture.auth(session)
        actor = auth.authenticate(fixture.race.owners[1][1])
        if ready:
            ready.wait(timeout=5)
        try:
            ReviewEvidenceService(auth, uuid4().hex).publish(
                actor,
                PublishEvidenceCommand(
                    application_id=fixture.command.application_id,
                    source_event_id=event_id,
                    expected_version=fixture.command.expected_version,
                    public_instruction="Please provide current synthetic income evidence.",
                ),
            )
            session.commit()
            return "published"
        except AuthError as error:
            session.rollback()
            return error.code


def test_two_publications_have_one_committed_winner(committed: CommittedReview) -> None:
    fixture, event_id = source(committed)
    ready = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as workers:
        jobs = [workers.submit(publish, fixture, event_id, ready) for _ in range(2)]
        assert sorted(job.result(timeout=10) for job in jobs) == [
            "published",
            "review_state_conflict",
        ]
    with fixture.race.sessions() as session:
        loan = session.get(LoanApplication, fixture.command.application_id)
        assert loan and loan.row_version == fixture.command.expected_version + 1
        assert session.scalar(select(func.count()).select_from(ReviewEvidenceRequest)) == 1


def test_cancellation_and_resolution_at_one_revision_cannot_both_commit(
    committed: CommittedReview,
) -> None:
    fixture, event_id = source(committed)
    assert publish(fixture, event_id) == "published"
    fixture = replace(
        fixture,
        command=ResolutionCommand.model_validate(
            fixture.command.model_dump()
            | {"expected_version": fixture.command.expected_version + 1}
        ),
    )
    with fixture.race.sessions() as session:
        request_id = session.scalars(select(ReviewEvidenceRequest.id)).one()
    ready = Barrier(2)

    def cancel() -> str:
        with fixture.race.sessions() as session:
            auth = fixture.auth(session)
            actor = auth.authenticate(fixture.race.owners[1][1])
            ready.wait(timeout=5)
            try:
                ReviewEvidenceService(auth, uuid4().hex).cancel(
                    actor,
                    CancelEvidenceCommand(
                        application_id=fixture.command.application_id,
                        request_id=request_id,
                        expected_version=fixture.command.expected_version,
                    ),
                )
                session.commit()
                return "cancelled"
            except AuthError as error:
                session.rollback()
                return error.code

    with ThreadPoolExecutor(max_workers=2) as workers:
        cancellation = workers.submit(cancel)
        resolution = workers.submit(resolve, fixture, ready)
        results = sorted([cancellation.result(timeout=10), resolution.result(timeout=10)])
        assert results in (
            ["cancelled", "review_state_conflict"],
            ["resolved", "review_state_conflict"],
        )
    with fixture.race.sessions() as session:
        row = session.get(ReviewEvidenceRequest, request_id)
        assert row is not None
        resolutions = session.scalar(select(func.count()).select_from(ReviewResolution)) or 0
        assert int(row.cancelled_at is not None) + resolutions == 1
        loan = session.get(LoanApplication, fixture.command.application_id)
        assert loan and loan.row_version == fixture.command.expected_version + 1


def test_runtime_can_publish_and_cancel_but_cannot_mutate_evidence(
    committed: CommittedReview,
) -> None:
    fixture, event_id = source(committed)
    engine = create_engine(_runtime_url().get_secret_value(), hide_parameters=True)
    try:
        with Session(engine) as session:
            auth = fixture.auth(session)
            actor = auth.authenticate(fixture.race.owners[1][1])
            evidence = ReviewEvidenceService(auth, uuid4().hex)
            evidence.publish(
                actor,
                PublishEvidenceCommand(
                    application_id=fixture.command.application_id,
                    source_event_id=event_id,
                    expected_version=fixture.command.expected_version,
                    public_instruction="Please provide current synthetic income evidence.",
                ),
            )
            session.commit()
            row = session.scalars(select(ReviewEvidenceRequest)).one()
            for statement in (
                "UPDATE review_evidence_requests SET public_instruction='Forbidden runtime change'",
                "DELETE FROM review_evidence_requests",
            ):
                with pytest.raises(ProgrammingError):
                    session.execute(text(statement))
                session.rollback()
            evidence.cancel(
                actor,
                CancelEvidenceCommand(
                    application_id=fixture.command.application_id,
                    request_id=row.id,
                    expected_version=fixture.command.expected_version + 1,
                ),
            )
            session.commit()
            with pytest.raises(IntegrityError):
                session.execute(
                    text("UPDATE review_evidence_requests SET cancelled_at=NULL, cancelled_by=NULL")
                )
            session.rollback()
    finally:
        engine.dispose()
