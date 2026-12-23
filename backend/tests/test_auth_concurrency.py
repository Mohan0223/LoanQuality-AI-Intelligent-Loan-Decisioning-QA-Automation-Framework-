"""Refresh replay across simultaneous committed PostgreSQL transactions.

Only the generated test account, its children and this test's keyed rate buckets
are removed in finally. The guarded maintenance target cannot select development.
"""

import secrets
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import sessionmaker

from app.core.auth_config import AuthSettings
from app.core.security import Security
from app.db.targets import assert_connection_target, load_target, target_engine
from app.models import (
    AccountToken,
    AuditLog,
    AuthRateLimit,
    Notification,
    RefreshToken,
    Role,
    SessionFamily,
    User,
    UserRole,
)
from app.services.authentication import AuthError, AuthService, SessionTokens


@dataclass(frozen=True)
class Attempt:
    status: int
    tokens: SessionTokens | None = field(default=None, repr=False)


def test_simultaneous_refresh_replay_revokes_the_winning_credentials() -> None:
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
    email = f"concurrency-{uuid4().hex}@example.test"
    request_prefix = f"concurrency-{uuid4().hex}"
    request_ids = {request_prefix, f"{request_prefix}-0", f"{request_prefix}-1"}
    bucket_keys = {security.rate_bucket("login:identity", email)}
    password = secrets.token_urlsafe(24)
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
                    full_name="Synthetic Concurrent Session Fixture",
                    password_hash=security.hash_password(password),
                    is_active=True,
                    email_verified=True,
                )
            )
            session.flush()
            session.add(UserRole(user_id=user_id, role_id=role_id))
        with sessions() as session, session.begin():
            initial = AuthService(session, settings, security).login(
                email, password, "", request_prefix
            )
        bucket_keys.add(
            security.rate_bucket("refresh:identity", security.digest(initial.refresh_token))
        )
        ready = Barrier(2)

        def attempt(index: int) -> Attempt:
            # Two real connections participate; neither transaction is an outer savepoint.
            with sessions() as session:
                ready.wait(timeout=5)
                service = AuthService(session, settings, security)
                try:
                    result = service.refresh(
                        initial.refresh_token,
                        initial.csrf_nonce,
                        "",
                        f"{request_prefix}-{index}",
                    )
                except AuthError as error:
                    if error.persist_changes:
                        session.commit()
                    else:
                        session.rollback()
                    return Attempt(error.status_code)
                session.commit()
                return Attempt(200, result)

        with ThreadPoolExecutor(max_workers=2) as workers:
            attempts = list(workers.map(attempt, (0, 1)))
        success_count = sum(result.status == 200 for result in attempts)
        rejected_count = sum(result.status == 401 for result in attempts)
        assert success_count == 1
        assert rejected_count == 1
        winner = next(result.tokens for result in attempts if result.tokens is not None)
        with sessions() as session:
            family = session.get(SessionFamily, initial.principal.sid)
            assert family is not None
            assert family.revoked_at is not None
            tokens = list(
                session.scalars(
                    select(RefreshToken).where(
                        RefreshToken.token_family_id == initial.principal.sid
                    )
                )
            )
            token_count = len(tokens)
            assert token_count == 2
            assert all(token.revoked_at is not None for token in tokens)
            with pytest.raises(AuthError) as initial_access:
                AuthService(session, settings, security).authenticate(initial.access_token)
            assert initial_access.value.status_code == 401
            with pytest.raises(AuthError) as winning_access:
                AuthService(session, settings, security).authenticate(winner.access_token)
            assert winning_access.value.status_code == 401
    finally:
        try:
            with engine.begin() as connection:
                assert_connection_target(connection, target)
                # UUID plus exact generated email guards all persistent account cleanup.
                selected: UUID | None = connection.scalar(
                    select(User.id).where(User.id == user_id, User.email == email)
                )
                if selected is not None:
                    family_ids = select(SessionFamily.id).where(SessionFamily.user_id == selected)
                    connection.execute(delete(Notification).where(Notification.user_id == selected))
                    connection.execute(delete(AccountToken).where(AccountToken.user_id == selected))
                    connection.execute(
                        delete(RefreshToken).where(RefreshToken.token_family_id.in_(family_ids))
                    )
                    connection.execute(
                        delete(AuditLog).where(
                            or_(
                                AuditLog.actor_id == selected,
                                AuditLog.target_id == selected,
                                AuditLog.target_id.in_(family_ids),
                                AuditLog.request_id.in_(request_ids),
                            )
                        )
                    )
                    connection.execute(
                        delete(SessionFamily).where(SessionFamily.user_id == selected)
                    )
                    connection.execute(delete(UserRole).where(UserRole.user_id == selected))
                    connection.execute(delete(User).where(User.id == selected, User.email == email))
                connection.execute(
                    delete(AuthRateLimit).where(AuthRateLimit.bucket_key.in_(bucket_keys))
                )
        finally:
            engine.dispose()
