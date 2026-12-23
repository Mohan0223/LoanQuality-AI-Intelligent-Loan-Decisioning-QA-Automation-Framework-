"""Committed independent transactions arbitrate identity claims and fence late replies."""

import secrets
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import Barrier, Event
from typing import Any
from uuid import UUID, uuid4

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.auth_config import AuthSettings
from app.core.kyc_config import KycSettings
from app.core.security import Security
from app.db.targets import assert_connection_target, load_target, target_engine
from app.models import LoanProduct, Role, User, UserRole
from app.schemas.kyc import DocumentMetadata
from app.schemas.loans import LoanCreate, LoanWithdraw
from app.services.authentication import AuthService
from app.services.kyc import KycResult, KycService
from app.services.loans import LoanService
from app.services.mock_providers import ProviderReport, ProviderRunner


@dataclass
class Race:
    sessions: sessionmaker[Session]
    auth: AuthSettings
    security: Security
    kyc: KycSettings
    owners: list[tuple[UUID, str, UUID, int]]
    reference: str


@pytest.fixture
def race() -> Iterator[Race]:
    target = load_target("test")
    engine = target_engine(target)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    settings = AuthSettings(
        _env_file=None,
        app_env="test",
        jwt_secret=SecretStr(secrets.token_urlsafe(64)),
        mail_encryption_key=SecretStr(Fernet.generate_key().decode()),
    )
    security = Security(settings)
    kyc = KycSettings(
        _env_file=None, app_env="test", document_key=SecretStr(Fernet.generate_key().decode())
    )
    reference = "SYN-ID-RACE-" + uuid4().hex.upper()
    owners: list[tuple[UUID, str, UUID, int]] = []
    generated: list[tuple[UUID, str]] = []
    try:
        with engine.connect() as connection:
            assert_connection_target(connection, target)
        for _ in range(2):
            user_id, email = uuid4(), f"kyc-race-{uuid4().hex}@example.test"
            generated.append((user_id, email))
            password = secrets.token_urlsafe(24)
            with sessions() as session, session.begin():
                role = session.scalar(select(Role.id).where(Role.code == "APPLICANT"))
                assert role is not None
                session.add(
                    User(
                        id=user_id,
                        email=email,
                        full_name="Synthetic KYC race",
                        password_hash=security.hash_password(password),
                        is_active=True,
                        email_verified=True,
                    )
                )
                session.flush()
                session.add(UserRole(user_id=user_id, role_id=role))
            with sessions() as session, session.begin():
                auth = AuthService(session, settings, security)
                token = auth.login(email, password, "", uuid4().hex).access_token
                principal = auth.authenticate(token)
                product = session.scalar(
                    select(LoanProduct.id).where(LoanProduct.code == "PERSONAL")
                )
                assert product is not None
                loan = LoanService(auth).create(
                    principal, LoanCreate(loan_product_id=product), uuid4().hex, uuid4().hex
                )
                application = UUID(str(loan.payload["id"]))
                manager = KycService(auth, kyc, uuid4().hex)
                version = 0
                for category in ("SYNTHETIC_IDENTITY", "ADDRESS_PROOF", "INCOME_PROOF"):
                    metadata = DocumentMetadata.model_validate(
                        {
                            "document_type": category,
                            "format": "pdf",
                            "synthetic_identity_reference": reference,
                            "expires_on": (
                                datetime.now(UTC).date() + timedelta(days=30)
                            ).isoformat(),
                        }
                    )
                    content, media, filename = manager.template(principal, application, metadata)
                    result = manager.upload(
                        principal,
                        application,
                        metadata,
                        filename,
                        media,
                        content,
                        version,
                        uuid4().hex,
                    )
                    version = result.version
                owners.append((user_id, token, application, version))
        yield Race(sessions, settings, security, kyc, owners, reference)
    finally:
        try:
            with engine.begin() as connection:
                assert_connection_target(connection, target)
                for user_id, email in generated:
                    owned = connection.scalar(
                        text("SELECT id FROM users WHERE id=:id AND email=:email"),
                        {"id": user_id, "email": email},
                    )
                    if owned is None:
                        continue
                    params = {"id": user_id}
                    loans = (
                        "SELECT l.id FROM loan_applications l JOIN applicants a "
                        "ON a.id=l.applicant_id WHERE a.user_id=:id"
                    )
                    connection.execute(
                        text(
                            "DELETE FROM decision_provider_attempts WHERE execution_id IN "
                            "(SELECT id FROM decision_executions "
                            f"WHERE application_id IN ({loans}))"
                        ),
                        params,
                    )
                    for decision_table in (
                        "loan_decisions",
                        "decision_executions",
                        "decision_assignments",
                    ):
                        connection.execute(
                            text(f"DELETE FROM {decision_table} WHERE application_id IN ({loans})"),
                            params,
                        )
                    for table in ("kyc_provider_attempts",):
                        connection.execute(
                            text(
                                f"DELETE FROM {table} WHERE verification_id IN "
                                "(SELECT id FROM kyc_verifications "
                                f"WHERE application_id IN ({loans}))"
                            ),
                            params,
                        )
                    connection.execute(
                        text("DELETE FROM synthetic_identity_claims WHERE owner_id=:id"), params
                    )
                    for table in (
                        "kyc_verifications",
                        "mock_provider_controls",
                        "kyc_documents",
                        "kyc_cases",
                        "application_status_history",
                        "financial_profiles",
                    ):
                        connection.execute(
                            text(f"DELETE FROM {table} WHERE application_id IN ({loans})"), params
                        )
                    connection.execute(
                        text("DELETE FROM idempotency_requests WHERE actor_id=:id"), params
                    )
                    connection.execute(text("DELETE FROM audit_logs WHERE actor_id=:id"), params)
                    connection.execute(
                        text(f"DELETE FROM loan_applications WHERE id IN ({loans})"), params
                    )
                    connection.execute(text("DELETE FROM applicants WHERE user_id=:id"), params)
                    connection.execute(
                        text(
                            "DELETE FROM refresh_tokens WHERE token_family_id IN "
                            "(SELECT id FROM session_families WHERE user_id=:id)"
                        ),
                        params,
                    )
                    for table in (
                        "session_families",
                        "notifications",
                        "account_tokens",
                        "user_roles",
                    ):
                        connection.execute(text(f"DELETE FROM {table} WHERE user_id=:id"), params)
                    connection.execute(
                        text("DELETE FROM users WHERE id=:id AND email=:email"),
                        {"id": user_id, "email": email},
                    )
                    connection.execute(
                        text("DELETE FROM auth_rate_limits WHERE bucket_key=:key"),
                        {"key": security.rate_bucket("login:identity", email)},
                    )
        finally:
            engine.dispose()


def verify(race: Race, index: int) -> KycResult:
    _, token, application, version = race.owners[index]
    with race.sessions() as session:
        session.execute(text("SET lock_timeout='5s'"))
        session.execute(text("SET statement_timeout='10s'"))
        auth = AuthService(session, race.auth, race.security)
        result = KycService(auth, race.kyc, uuid4().hex).verify(
            auth.authenticate(token), application, version, uuid4().hex
        )
        session.commit()
        return result


def test_concurrent_owners_atomically_claim_one_synthetic_identity(
    race: Race,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ready = Barrier(2)
    original = ProviderRunner.run

    def synchronized(self: ProviderRunner, *args: Any, **kwargs: Any) -> ProviderReport:
        ready.wait(timeout=10)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(ProviderRunner, "run", synchronized)
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(lambda index: verify(race, index), (0, 1)))
    statuses = [result.payload["verification"]["status"] for result in results]  # type: ignore[index]
    assert sorted(statuses) == ["MANUAL_REVIEW", "VERIFIED"]
    with race.sessions() as session:
        assert (
            session.scalar(
                text(
                    "SELECT count(*) FROM synthetic_identity_claims WHERE identity_reference=:ref"
                ),
                {"ref": race.reference},
            )
            == 1
        )


def test_provider_wait_releases_locks_and_withdrawal_fences_late_success(
    race: Race,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entered, release = Event(), Event()
    original = ProviderRunner.run

    def paused(self: ProviderRunner, *args: Any, **kwargs: Any) -> ProviderReport:
        entered.set()
        assert release.wait(timeout=15)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(ProviderRunner, "run", paused)
    with ThreadPoolExecutor(max_workers=1) as workers:
        pending = workers.submit(verify, race, 0)
        try:
            assert entered.wait(timeout=10)
            _, token, application, _ = race.owners[0]
            with race.sessions() as session, session.begin():
                session.execute(text("SET LOCAL lock_timeout='3s'"))
                auth = AuthService(session, race.auth, race.security)
                withdrawn = LoanService(auth).withdraw(
                    auth.authenticate(token),
                    application,
                    LoanWithdraw(reason="Synthetic concurrent withdrawal"),
                    1,
                    uuid4().hex,
                )
                assert withdrawn.payload["status"] == "WITHDRAWN"
            # The second connection committed while the provider is still paused.
        finally:
            release.set()
        result = pending.result(timeout=10)
    assert result.http_status == 503
    assert result.payload["verification"]["reason_codes"] == ["APPLICATION_WITHDRAWN"]  # type: ignore[index]
