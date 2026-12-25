"""Durable local notification delivery against guarded, rollback-only PostgreSQL."""

import secrets
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email import policy
from email.parser import BytesParser
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import update
from sqlalchemy.orm import Session, sessionmaker

from app.core.auth_config import AuthSettings
from app.core.security import Security
from app.db.targets import assert_connection_target, load_target, target_engine
from app.models import Notification, User
from app.services.authentication import AuthError, AuthService
from app.services.mailbox import FileMailbox, MailDispatcher, ResendMailbox


@pytest.fixture
def mail_sessions() -> Iterator[sessionmaker[Session]]:
    target = load_target("test")
    engine = target_engine(target)
    try:
        with engine.connect() as connection:
            assert_connection_target(connection, target)
            connection.rollback()
            transaction = connection.begin()
            factory = sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            try:
                yield factory
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


@pytest.fixture(scope="module")
def mail_configuration() -> AuthSettings:
    return AuthSettings(
        _env_file=None,
        app_env="test",
        jwt_secret=SecretStr(secrets.token_urlsafe(64)),
        mail_encryption_key=SecretStr(Fernet.generate_key().decode("ascii")),
    )


@dataclass
class MailContext:
    sessions: sessionmaker[Session]
    configuration: AuthSettings
    security: Security
    mailbox: FileMailbox


@pytest.fixture
def mail(
    mail_sessions: sessionmaker[Session], mail_configuration: AuthSettings, tmp_path: Path
) -> MailContext:
    return MailContext(
        mail_sessions, mail_configuration, Security(mail_configuration), FileMailbox(tmp_path)
    )


def queue(mail: MailContext, *, expired: bool = False, corrupt: bool = False) -> UUID:
    now = datetime.now(UTC)
    expiry = now + timedelta(minutes=-1 if expired else 30)
    identifier = uuid4()
    with mail.sessions() as session, session.begin():
        user = User(
            id=uuid4(),
            email=f"mailbox-{uuid4().hex}@example.test",
            full_name="Synthetic Mail Recipient",
            password_hash="synthetic-unused-hash",
        )
        session.add(user)
        session.flush()
        session.add(
            Notification(
                id=identifier,
                user_id=user.id,
                recipient=user.email,
                template="VERIFY_EMAIL",
                dedup_key=f"VERIFY_EMAIL:{uuid4()}",
                payload_encrypted="corrupted-ciphertext"
                if corrupt
                else mail.security.encrypt_payload(
                    {
                        "token": secrets.token_urlsafe(48),
                        "purpose": "VERIFY_EMAIL",
                        "expires_at": expiry.isoformat(),
                    }
                ),
                next_attempt_at=now,
            )
        )
    return identifier


def notification(mail: MailContext, identifier: UUID) -> Notification:
    with mail.sessions() as session:
        item = session.get(Notification, identifier)
        assert item is not None
        return item


class RetryableMailbox(FileMailbox):
    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.fail = True
        self.calls = 0

    def deliver(
        self, notification_id: UUID, recipient: str, template: str, payload: dict[str, str]
    ) -> Path:
        self.calls += 1
        if self.fail:
            raise OSError("Synthetic private provider diagnostics")
        return super().deliver(notification_id, recipient, template, payload)


def test_capture_is_mime_and_repeated_delivery_uses_one_immutable_file(tmp_path: Path) -> None:
    mailbox = FileMailbox(tmp_path)
    identifier = uuid4()
    recipient = "synthetic-recipient@example.test"
    payload = {
        "token": secrets.token_urlsafe(48),
        "purpose": "VERIFY_EMAIL",
        "expires_at": (datetime.now(UTC) + timedelta(minutes=30)).isoformat(),
    }
    delivered = mailbox.deliver(identifier, recipient, "VERIFY_EMAIL", payload)
    before = delivered.read_bytes()
    message = BytesParser(policy=policy.default).parsebytes(before)
    assert message["To"] == recipient
    assert message["Message-ID"] == f"<{identifier}@loanquality.test>"
    part = message.get_body(preferencelist=("plain",))
    assert part is not None
    body = str(part.get_content())
    token_captured = f"Token: {payload['token']}" in body
    assert token_captured
    payload["token"] = secrets.token_urlsafe(48)
    repeated = mailbox.deliver(identifier, recipient, "VERIFY_EMAIL", payload)
    unchanged = repeated.read_bytes() == before
    assert unchanged
    assert len(list(tmp_path.iterdir())) == 1


def test_resend_delivery_uses_scoped_key_and_idempotency(monkeypatch: pytest.MonkeyPatch) -> None:
    identifier = uuid4()
    payload = {
        "token": secrets.token_urlsafe(48),
        "purpose": "VERIFY_EMAIL",
        "expires_at": (datetime.now(UTC) + timedelta(minutes=30)).isoformat(),
    }
    captured: dict[str, object] = {}

    def fake_post(url: str, **kwargs: object) -> object:
        captured["url"] = url
        captured.update(kwargs)
        import httpx

        return httpx.Response(200, request=httpx.Request("POST", url))

    monkeypatch.setattr("app.services.mailbox.httpx.post", fake_post)
    ResendMailbox("sending-secret", "LoanQuality AI <no-reply@example.test>").deliver(
        identifier,
        "recipient@example.test",
        "VERIFY_EMAIL",
        payload,
    )

    assert captured["url"] == "https://api.resend.com/emails"
    headers = captured["headers"]
    assert isinstance(headers, dict)
    assert headers["Authorization"] == "Bearer sending-secret"
    assert headers["Idempotency-Key"] == f"loanquality-notification-{identifier}"
    body = captured["json"]
    assert isinstance(body, dict)
    assert body["to"] == ["recipient@example.test"]
    assert body["text"] and payload["token"] in body["text"]


def test_pending_retry_respects_backoff_without_spending_another_attempt(mail: MailContext) -> None:
    identifier = queue(mail)
    mailbox = RetryableMailbox(mail.mailbox.root)
    dispatcher = MailDispatcher(mail.sessions, mail.configuration, mailbox)
    assert not dispatcher.send(identifier)
    assert not dispatcher.send(identifier)
    assert mailbox.calls == 1
    assert notification(mail, identifier).attempts == 1
    assert not dispatcher.send(identifier, force=True)
    assert mailbox.calls == 2
    assert notification(mail, identifier).attempts == 2


def test_five_delivery_failures_exhaust_retry_budget(mail: MailContext) -> None:
    identifier = queue(mail)
    mailbox = RetryableMailbox(mail.mailbox.root)
    dispatcher = MailDispatcher(mail.sessions, mail.configuration, mailbox)
    for _ in range(5):
        assert not dispatcher.send(identifier, force=True)
    failed = notification(mail, identifier)
    assert failed.status == "FAILED"
    assert failed.attempts == 5
    assert failed.payload_encrypted is not None
    assert failed.last_error_code == "DELIVERY_FAILED"
    mailbox.fail = False
    assert not dispatcher.send(identifier, force=True)
    assert mailbox.calls == 5
    assert not list(mail.mailbox.root.glob("*.eml"))


def test_decryptable_wrong_purpose_payload_is_discarded_before_provider_call(
    mail: MailContext,
) -> None:
    identifier = queue(mail)
    encrypted = mail.security.encrypt_payload(
        {
            "token": secrets.token_urlsafe(48),
            "purpose": "RESET_PASSWORD",
            "expires_at": (datetime.now(UTC) + timedelta(minutes=30)).isoformat(),
        }
    )
    with mail.sessions() as session, session.begin():
        session.execute(
            update(Notification)
            .where(Notification.id == identifier)
            .values(payload_encrypted=encrypted)
        )
    mailbox = RetryableMailbox(mail.mailbox.root)
    dispatcher = MailDispatcher(mail.sessions, mail.configuration, mailbox)
    assert not dispatcher.send(identifier)
    failed = notification(mail, identifier)
    assert failed.status == "FAILED"
    assert failed.last_error_code == "INVALID_PAYLOAD"
    assert failed.payload_encrypted is None
    assert failed.attempts == 1
    assert failed.claim_id is None
    assert failed.lease_until is None
    assert failed.sent_at is None
    assert mailbox.calls == 0
    assert not list(mail.mailbox.root.glob("*.eml"))
    assert not dispatcher.send(identifier, force=True)
    assert notification(mail, identifier).attempts == 1
    assert mailbox.calls == 0


def test_stale_worker_cannot_acknowledge_new_claim_and_retry_does_not_duplicate(
    mail: MailContext,
) -> None:
    identifier = queue(mail)
    replacement_claim = uuid4()

    class ReclaimedMailbox(FileMailbox):
        def deliver(
            self, notification_id: UUID, recipient: str, template: str, payload: dict[str, str]
        ) -> Path:
            result = super().deliver(notification_id, recipient, template, payload)
            # Simulate another worker reclaiming after a delayed provider response.
            with mail.sessions() as session, session.begin():
                session.execute(
                    update(Notification)
                    .where(Notification.id == notification_id)
                    .values(
                        claim_id=replacement_claim,
                        lease_until=datetime.now(UTC) + timedelta(seconds=60),
                    )
                )
            return result

    dispatcher = MailDispatcher(
        mail.sessions, mail.configuration, ReclaimedMailbox(mail.mailbox.root)
    )
    assert not dispatcher.send(identifier)
    stale = notification(mail, identifier)
    assert stale.status == "SENDING"
    assert stale.claim_id == replacement_claim
    assert stale.sent_at is None
    assert stale.payload_encrypted is not None
    before = (mail.mailbox.root / f"{identifier}.eml").read_bytes()
    with mail.sessions() as session, session.begin():
        session.execute(
            update(Notification)
            .where(Notification.id == identifier)
            .values(lease_until=datetime.now(UTC) - timedelta(seconds=1))
        )
    assert MailDispatcher(mail.sessions, mail.configuration, mail.mailbox).send(identifier)
    delivered = notification(mail, identifier)
    assert delivered.status == "SENT"
    assert delivered.attempts == 2
    assert delivered.payload_encrypted is None
    unchanged = (mail.mailbox.root / f"{identifier}.eml").read_bytes() == before
    assert unchanged
    assert len(list(mail.mailbox.root.glob("*.eml"))) == 1


def test_superseded_inflight_mail_cannot_acknowledge_or_retry_and_token_is_revoked(
    mail: MailContext,
) -> None:
    email = f"inflight-cancel-{uuid4().hex}@example.test"
    with mail.sessions() as session:
        service = AuthService(session, mail.configuration, mail.security)
        service.register(
            email, "Synthetic Cancellation Fixture", secrets.token_urlsafe(24), True, "", "cancel"
        )
        identifier = service.notification_ids[0]
        session.commit()
    original = notification(mail, identifier)
    assert original.payload_encrypted is not None
    previous_token = mail.security.decrypt_payload(original.payload_encrypted)["token"]
    replacement_ids: list[UUID] = []

    class SupersededMailbox(FileMailbox):
        def deliver(
            self, notification_id: UUID, recipient: str, template: str, payload: dict[str, str]
        ) -> Path:
            # A provider already writing cannot be recalled. Cancel while it is in flight,
            # before the old worker acknowledges, using the real public resend operation.
            result = super().deliver(notification_id, recipient, template, payload)
            with mail.sessions() as session:
                resend = AuthService(session, mail.configuration, mail.security)
                resend.resend_verification(email, "", "cancel-inflight")
                replacement_ids.extend(resend.notification_ids)
                session.commit()
            return result

    dispatcher = MailDispatcher(
        mail.sessions, mail.configuration, SupersededMailbox(mail.mailbox.root)
    )
    assert not dispatcher.send(identifier)
    cancelled = notification(mail, identifier)
    assert cancelled.status == "FAILED"
    assert cancelled.last_error_code == "SUPERSEDED"
    assert cancelled.claim_id is None
    assert cancelled.lease_until is None
    assert cancelled.payload_encrypted is None
    assert cancelled.sent_at is None
    assert cancelled.attempts == 1
    assert not dispatcher.send(identifier, force=True)
    assert len(list(mail.mailbox.root.glob("*.eml"))) == 1
    with mail.sessions() as session:
        check = AuthService(session, mail.configuration, mail.security)
        with pytest.raises(AuthError) as rejected:
            check.verify_email(previous_token, "", "cancel-token-check")
        assert rejected.value.code == "invalid_token"
        session.commit()
    assert len(replacement_ids) == 1
    assert MailDispatcher(mail.sessions, mail.configuration, mail.mailbox).send(replacement_ids[0])
    assert notification(mail, replacement_ids[0]).status == "SENT"
    assert len(list(mail.mailbox.root.glob("*.eml"))) == 2
