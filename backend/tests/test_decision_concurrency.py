"""Committed multi-connection decision claim and late-provider fencing checks."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event, Lock
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select
from test_kyc_concurrency import Race
from test_kyc_concurrency import race as race

from app.models import LoanApplication, Role, User, UserRole
from app.models.decisions import DecisionAssignment, DecisionExecution, LoanDecision
from app.schemas.loans import ApplicantProfilePatch, LoanPatch, LoanSubmit
from app.services.authentication import AuthError, AuthService
from app.services.decisions import DecisionService
from app.services.kyc import KycResult, KycService
from app.services.loans import LoanService
from app.services.mock_providers import ProviderReport, ProviderRunner


def prepare(race: Race) -> None:
    user, token, app, kyc_version = race.owners[0]
    with race.sessions() as session:
        auth = AuthService(session, race.auth, race.security)
        principal = auth.authenticate(token)
        loans = LoanService(auth)
        loans.update_profile(
            principal,
            ApplicantProfilePatch.model_validate(
                {
                    "date_of_birth": "1995-04-12",
                    "employment_type": "SALARIED",
                    "employment_months": 48,
                    "synthetic_phone": "SYN-PHONE-DEC-RACE",
                    "synthetic_address_reference": "SYN-ADDR-DEC-RACE",
                }
            ),
            1,
            uuid4().hex,
        )
        loan = loans.update(
            principal,
            app,
            LoanPatch.model_validate(
                {
                    "requested_amount": "200000.00",
                    "tenure_months": 24,
                    "purpose": "Synthetic decision race",
                    "synthetic_kyc_reference": "SYN-KYC-DEC-RACE",
                    "financial_profile": {
                        "monthly_income": "0.00",
                        "existing_monthly_debt": "1000.00",
                        "monthly_expenses": "2000.00",
                        "declared_credit_score": 300,
                    },
                }
            ),
            1,
            uuid4().hex,
        )
        session.commit()
        checked = KycService(auth, race.kyc, uuid4().hex).verify(
            principal, app, kyc_version, uuid4().hex
        )
        assert checked.payload["case"]["status"] == "VERIFIED"  # type: ignore[index]
        session.commit()
        race.owners[0] = (user, token, app, loan.version)


def start(race: Race, index: int, key: str, recover: bool = False) -> KycResult:
    _, token, _, _ = race.owners[index]
    app, version = race.owners[0][2:]
    with race.sessions() as session:
        auth = AuthService(session, race.auth, race.security)
        if recover:
            row = session.get(LoanApplication, app)
            assert row is not None
            version = row.row_version
        result = DecisionService(auth, race.kyc, uuid4().hex).start(
            auth.authenticate(token),
            app,
            version,
            key,
            None if recover else LoanSubmit(accepted_demo_terms=True),
        )
        session.commit()
        return result


def pause_first(monkeypatch: pytest.MonkeyPatch) -> tuple[Event, Event]:
    entered, release, lock = Event(), Event(), Lock()
    original = ProviderRunner.run

    def paused(self: ProviderRunner, *args: Any, **kwargs: Any) -> ProviderReport:
        with lock:
            first = not entered.is_set()
            if first:
                entered.set()
        if first:
            assert release.wait(timeout=20)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(ProviderRunner, "run", paused)
    return entered, release


def test_same_key_concurrent_submission_has_one_execution_and_outcome(
    race: Race, monkeypatch: pytest.MonkeyPatch
) -> None:
    prepare(race)
    entered, release = pause_first(monkeypatch)
    key = uuid4().hex
    with ThreadPoolExecutor(max_workers=2) as workers:
        first = workers.submit(start, race, 0, key)
        try:
            assert entered.wait(timeout=10)
            second = workers.submit(start, race, 0, key)
            with pytest.raises(AuthError) as conflict:
                second.result(timeout=5)
            assert conflict.value.code == "evaluation_in_progress"
        finally:
            release.set()
        completed = first.result(timeout=15)
    assert completed.payload["status"] == "APPROVED"
    replay = start(race, 0, key)
    assert replay.replayed and replay.payload == completed.payload
    with race.sessions() as session:
        assert session.scalar(select(func.count()).select_from(DecisionExecution)) == 1
        assert session.scalar(select(func.count()).select_from(LoanDecision)) == 1


def test_revoked_actor_during_provider_wait_cannot_publish_an_outcome(
    race: Race, monkeypatch: pytest.MonkeyPatch
) -> None:
    prepare(race)
    entered, release = pause_first(monkeypatch)
    with ThreadPoolExecutor(max_workers=1) as workers:
        pending = workers.submit(start, race, 0, uuid4().hex)
        try:
            assert entered.wait(timeout=10)
            with race.sessions() as session, session.begin():
                user = session.get(User, race.owners[0][0])
                assert user is not None
                user.is_active = False
        finally:
            release.set()
        with pytest.raises(AuthError) as revoked:
            pending.result(timeout=15)
        assert revoked.value.status_code == 401
    with race.sessions() as session:
        assert session.scalar(select(func.count()).select_from(LoanDecision)) == 0
        assert session.scalars(select(DecisionExecution.status)).one() == "FAILED"


def test_expired_claim_recovery_fences_old_provider_without_overwriting_new_decision(
    race: Race, monkeypatch: pytest.MonkeyPatch
) -> None:
    prepare(race)
    evaluator, _, _, _ = race.owners[1]
    with race.sessions() as session, session.begin():
        role = session.scalar(select(Role.id).where(Role.code == "RISK_ANALYST"))
        assert role is not None
        session.execute(delete(UserRole).where(UserRole.user_id == evaluator))
        session.add(UserRole(user_id=evaluator, role_id=role))
        session.add(DecisionAssignment(application_id=race.owners[0][2], evaluator_id=evaluator))
    entered, release = pause_first(monkeypatch)
    with ThreadPoolExecutor(max_workers=2) as workers:
        original = workers.submit(start, race, 0, uuid4().hex)
        try:
            assert entered.wait(timeout=10)
            with race.sessions() as session, session.begin():
                run = session.scalars(
                    select(DecisionExecution).where(DecisionExecution.status == "RUNNING")
                ).one()
                run.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            recovered = workers.submit(start, race, 1, uuid4().hex, True).result(timeout=15)
            assert recovered.payload["status"] == "APPROVED"
        finally:
            release.set()
        late = original.result(timeout=10)
    assert late.http_status == 503 and late.payload["status"] == "PROCESSING_ERROR"
    with race.sessions() as session:
        loan = session.get(LoanApplication, race.owners[0][2])
        assert loan is not None and loan.status == "APPROVED"
        assert sorted(session.scalars(select(DecisionExecution.status))) == ["COMPLETED", "FAILED"]
        assert session.scalar(select(func.count()).select_from(LoanDecision)) == 1
