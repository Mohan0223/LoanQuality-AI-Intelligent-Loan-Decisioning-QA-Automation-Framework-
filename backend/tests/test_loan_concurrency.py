"""Same-key loan effects across two independently committed PostgreSQL transactions."""

import secrets
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from threading import Barrier
from typing import Literal
from uuid import UUID, uuid4

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import delete, func, or_, select, text
from sqlalchemy.orm import sessionmaker

from app.core.auth_config import AuthSettings
from app.core.security import Security
from app.db.targets import assert_connection_target, load_target, target_engine
from app.models import (
    AccountToken,
    Applicant,
    ApplicationStatusHistory,
    AuditLog,
    AuthRateLimit,
    FinancialProfile,
    IdempotencyRequest,
    LoanApplication,
    LoanProduct,
    Notification,
    RefreshToken,
    Role,
    SessionFamily,
    User,
    UserRole,
)
from app.schemas.loans import ApplicantProfilePatch, LoanCreate, LoanPatch, LoanSubmit
from app.services.authentication import AuthService
from app.services.loans import LoanResult, LoanService


@dataclass(frozen=True)
class Attempt:
    backend_pid: int
    result: LoanResult


@pytest.mark.parametrize("operation", ["create", "submit"])
def test_simultaneous_same_key_has_one_loan_effect(
    operation: Literal["create", "submit"],
) -> None:
    target = load_target("test")
    engine = target_engine(target)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    settings = AuthSettings(
        _env_file=None,
        app_env="test",
        jwt_secret=SecretStr(secrets.token_urlsafe(64)),
        mail_encryption_key=SecretStr(Fernet.generate_key().decode("ascii")),
    )
    security = Security(settings)
    user_id = uuid4()
    email = f"loan-concurrency-{uuid4().hex}@example.test"
    password = secrets.token_urlsafe(24)
    request_id = f"loan-race-{uuid4().hex}"
    key = uuid4().hex
    try:
        with engine.connect() as connection:
            assert_connection_target(connection, target)
        with sessions() as session, session.begin():
            role_id = session.scalar(select(Role.id).where(Role.code == "APPLICANT"))
            assert role_id is not None
            session.add(
                User(
                    id=user_id,
                    email=email,
                    full_name="Synthetic Loan Concurrency Fixture",
                    password_hash=security.hash_password(password),
                    is_active=True,
                    email_verified=True,
                )
            )
            session.flush()
            session.add(UserRole(user_id=user_id, role_id=role_id))
        with sessions() as session, session.begin():
            credentials = AuthService(session, settings, security).login(
                email, password, "", request_id
            )
        loan_id: UUID | None = None
        expected_version = 1
        if operation == "submit":
            with sessions() as session, session.begin():
                auth = AuthService(session, settings, security)
                principal = auth.authenticate(credentials.access_token)
                service = LoanService(auth)
                created = service.create(principal, LoanCreate(), uuid4().hex, request_id)
                loan_id = UUID(str(created.payload["id"]))
                service.update_profile(
                    principal,
                    ApplicantProfilePatch.model_validate(
                        {
                            "date_of_birth": "1995-04-12",
                            "employment_type": "SALARIED",
                            "employment_months": 48,
                            "synthetic_phone": "SYN-PHONE-RACE",
                            "synthetic_address_reference": "SYN-ADDR-RACE",
                        }
                    ),
                    1,
                    request_id,
                )
                product_id = session.scalar(
                    select(LoanProduct.id).where(LoanProduct.code == "PERSONAL")
                )
                assert product_id is not None
                saved = service.update(
                    principal,
                    loan_id,
                    LoanPatch.model_validate(
                        {
                            "loan_product_id": product_id,
                            "requested_amount": "200000.00",
                            "tenure_months": 24,
                            "purpose": "Synthetic concurrency validation",
                            "synthetic_kyc_reference": "SYN-KYC-RACE",
                            "financial_profile": {
                                "monthly_income": "0.00",
                                "existing_monthly_debt": "1000.00",
                                "monthly_expenses": "2000.00",
                                "declared_credit_score": 599,
                            },
                        }
                    ),
                    1,
                    request_id,
                )
                expected_version = saved.version
        ready = Barrier(2)

        def attempt(index: int) -> Attempt:
            with sessions() as session, session.begin():
                session.execute(text("SET LOCAL lock_timeout = '10s'"))
                session.execute(text("SET LOCAL statement_timeout = '15s'"))
                backend_pid = session.scalar(select(func.pg_backend_pid()))
                assert isinstance(backend_pid, int)
                auth = AuthService(session, settings, security)
                principal = auth.authenticate(credentials.access_token)
                ready.wait(timeout=10)
                service = LoanService(auth)
                if operation == "create":
                    result = service.create(principal, LoanCreate(), key, f"{request_id}-{index}")
                else:
                    assert loan_id is not None
                    result = service.submit(
                        principal,
                        loan_id,
                        LoanSubmit(accepted_demo_terms=True),
                        key,
                        expected_version,
                        f"{request_id}-{index}",
                    )
                # The context commits each worker's transaction before returning it.
                return Attempt(backend_pid, result)

        with ThreadPoolExecutor(max_workers=2) as workers:
            attempts = list(workers.map(attempt, (0, 1)))
        assert len({attempt.backend_pid for attempt in attempts}) == 2
        assert sum(attempt.result.replayed for attempt in attempts) == 1
        first, second = (attempt.result for attempt in attempts)
        assert first.payload == second.payload
        assert first.version == second.version == (1 if operation == "create" else 3)
        assert first.payload["status"] == ("DRAFT" if operation == "create" else "SUBMITTED")
        assert first.payload["assessment_available"] is False
        identifier = UUID(str(first.payload["id"]))
        scope = "loan.create" if operation == "create" else f"loan.submit:{identifier}"
        with sessions() as session:
            owned = select(LoanApplication.id).join(Applicant).where(Applicant.user_id == user_id)
            assert list(session.scalars(owned)) == [identifier]
            assert (
                session.scalar(
                    select(func.count()).select_from(Applicant).where(Applicant.user_id == user_id)
                )
                == 1
            )
            assert (
                session.scalar(
                    select(func.count())
                    .select_from(FinancialProfile)
                    .where(FinancialProfile.application_id == identifier)
                )
                == 1
            )
            assert (
                session.scalar(
                    select(func.count())
                    .select_from(IdempotencyRequest)
                    .where(
                        IdempotencyRequest.actor_id == user_id,
                        IdempotencyRequest.request_scope == scope,
                        IdempotencyRequest.idempotency_key == key,
                    )
                )
                == 1
            )
            states = list(
                session.scalars(
                    select(ApplicationStatusHistory.to_status)
                    .where(ApplicationStatusHistory.application_id == identifier)
                    .order_by(ApplicationStatusHistory.occurred_at)
                )
            )
            assert states == (["DRAFT"] if operation == "create" else ["DRAFT", "SUBMITTED"])
            event = "loan.created" if operation == "create" else "loan.submitted"
            assert (
                session.scalar(
                    select(func.count())
                    .select_from(AuditLog)
                    .where(AuditLog.target_id == identifier, AuditLog.event_name == event)
                )
                == 1
            )
            latest = LoanService(AuthService(session, settings, security)).get(
                credentials.principal, identifier
            )
            latest_payload, original_payload = dict(latest.payload), dict(first.payload)
            # PostgreSQL may display the same timestamptz instant in its session zone.
            for field in ("created_at", "updated_at", "submitted_at", "accepted_terms_at"):
                current_time, original_time = latest_payload.pop(field), original_payload.pop(field)
                if current_time is None or original_time is None:
                    assert current_time is original_time is None
                else:
                    assert datetime.fromisoformat(str(current_time)) == datetime.fromisoformat(
                        str(original_time)
                    )
            assert latest_payload == original_payload
    finally:
        try:
            with engine.begin() as connection:
                assert_connection_target(connection, target)
                selected = connection.scalar(
                    select(User.id).where(User.id == user_id, User.email == email)
                )
                if selected is not None:
                    # Only the exact generated owner and its dependent records are removed.
                    applicants = select(Applicant.id).where(Applicant.user_id == selected)
                    loans = select(LoanApplication.id).where(
                        LoanApplication.applicant_id.in_(applicants)
                    )
                    families = select(SessionFamily.id).where(SessionFamily.user_id == selected)
                    connection.execute(
                        delete(IdempotencyRequest).where(IdempotencyRequest.actor_id == selected)
                    )
                    connection.execute(
                        delete(ApplicationStatusHistory).where(
                            ApplicationStatusHistory.application_id.in_(loans)
                        )
                    )
                    connection.execute(
                        delete(FinancialProfile).where(FinancialProfile.application_id.in_(loans))
                    )
                    connection.execute(
                        delete(AuditLog).where(
                            or_(
                                AuditLog.actor_id == selected,
                                AuditLog.target_id == selected,
                                AuditLog.target_id.in_(applicants),
                                AuditLog.target_id.in_(loans),
                                AuditLog.target_id.in_(families),
                            )
                        )
                    )
                    connection.execute(delete(LoanApplication).where(LoanApplication.id.in_(loans)))
                    connection.execute(delete(Applicant).where(Applicant.user_id == selected))
                    connection.execute(delete(Notification).where(Notification.user_id == selected))
                    connection.execute(delete(AccountToken).where(AccountToken.user_id == selected))
                    connection.execute(
                        delete(RefreshToken).where(RefreshToken.token_family_id.in_(families))
                    )
                    connection.execute(
                        delete(SessionFamily).where(SessionFamily.user_id == selected)
                    )
                    connection.execute(delete(UserRole).where(UserRole.user_id == selected))
                    connection.execute(delete(User).where(User.id == selected, User.email == email))
                connection.execute(
                    delete(AuthRateLimit).where(
                        AuthRateLimit.bucket_key == security.rate_bucket("login:identity", email)
                    )
                )
        finally:
            engine.dispose()
