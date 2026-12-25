"""Private local mail capture and a leased, encrypted notification outbox."""

import re
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path
from typing import Protocol, get_args
from uuid import UUID, uuid4

import httpx
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.auth_config import AuthSettings
from app.core.security import Security
from app.models import Notification
from app.services.manual_review import ResolutionCommand
from app.services.review_evidence_domain import EvidenceDocumentType

SessionFactory = Callable[[], Session]


class DeliveryMailbox(Protocol):
    """Minimal delivery contract shared by local capture and external providers."""

    def deliver(
        self,
        notification_id: UUID,
        recipient: str,
        template: str,
        payload: dict[str, str],
    ) -> object: ...


def _expires(payload: dict[str, str]) -> datetime:
    expiry = datetime.fromisoformat(payload["expires_at"])
    if expiry.tzinfo is None:
        raise ValueError("Notification expiry must include a timezone.")
    return expiry


def _validate_payload(payload: dict[str, str], template: str) -> datetime:
    if template == "REVIEW_EVIDENCE_REQUEST":
        if (
            set(payload)
            != {
                "purpose",
                "application_id",
                "request_id",
                "document_type",
                "public_instruction",
                "expires_at",
            }
            or payload.get("purpose") != template
            or payload.get("document_type") not in get_args(EvidenceDocumentType)
            or not 10 <= len(payload.get("public_instruction", "")) <= 1000
        ):
            raise ValueError("Invalid local notification payload.")
        UUID(payload["application_id"])
        UUID(payload["request_id"])
        ResolutionCommand.valid_reason(payload["public_instruction"])
        return _expires(payload)
    if template == "REVIEW_OUTCOME":
        if (
            set(payload)
            != {
                "purpose",
                "application_id",
                "resolution_id",
                "outcome",
                "reason_code",
                "expires_at",
            }
            or payload.get("purpose") != template
            or (payload.get("outcome"), payload.get("reason_code"))
            not in {("APPROVED", "MANUAL_APPROVAL"), ("REJECTED", "MANUAL_REJECTION")}
        ):
            raise ValueError("Invalid local notification payload.")
        UUID(payload["application_id"])
        UUID(payload["resolution_id"])
        return _expires(payload)
    if (
        template not in {"VERIFY_EMAIL", "RESET_PASSWORD"}
        or payload.get("purpose") != template
        or re.fullmatch(r"[A-Za-z0-9_-]{32,256}", payload.get("token", "")) is None
    ):
        raise ValueError("Invalid local notification payload.")
    return _expires(payload)


class FileMailbox:
    """Capture simulated mail in ignored local files; never contact an email service."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def deliver(
        self,
        notification_id: UUID,
        recipient: str,
        template: str,
        payload: dict[str, str],
    ) -> Path:
        if not recipient or "\r" in recipient or "\n" in recipient:
            raise ValueError("Invalid local notification.")
        _validate_payload(payload, template)
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        destination = self.root / f"{notification_id}.eml"
        if destination.exists():
            return destination
        message = EmailMessage(policy=SMTP)
        message["From"] = "LoanQuality local capture <no-reply@loanquality.test>"
        message["To"] = recipient
        message["Subject"] = (
            "Your synthetic review outcome"
            if template == "REVIEW_OUTCOME"
            else (
                "Verify your LoanQuality account"
                if template == "VERIFY_EMAIL"
                else "Reset your LoanQuality password"
            )
        )
        message["Message-ID"] = f"<{notification_id}@loanquality.test>"
        if template == "REVIEW_EVIDENCE_REQUEST":
            message.replace_header("Subject", "Additional synthetic evidence requested")
        content = (
            "Local development notification. No external email was sent.\n\n"
            f"Purpose: {template}\n"
            f"Token: {payload.get('token', '')}\n"
            f"Expires: {payload['expires_at']}\n"
        )
        if template == "REVIEW_OUTCOME":
            content = (
                "Local development notification. No external email was sent.\n\n"
                f"Application: {payload['application_id']}\n"
                f"Outcome: {payload['outcome']}\n"
                f"Reason: {payload['reason_code']}\n"
                "This synthetic demonstration is not a credit offer.\n"
            )
        if template == "REVIEW_EVIDENCE_REQUEST":
            content = (
                "Local development notification. No external email was sent.\n\n"
                f"Application: {payload['application_id']}\n"
                f"Request: {payload['request_id']}\n"
                f"Document category: {payload['document_type']}\n"
                f"Instruction: {payload['public_instruction']}\n"
                f"Expires: {payload['expires_at']}\n"
                "Check current request status before responding. "
                "Requests may close or be cancelled.\n"
                "This synthetic demonstration is not a credit offer.\n"
            )
        message.set_content(content)
        temporary: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", prefix=f".{notification_id}.", suffix=".tmp", dir=self.root, delete=False
            ) as stream:
                temporary = Path(stream.name)
                stream.write(message.as_bytes())
                stream.flush()
            temporary.replace(destination)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        return destination


def _message_content(template: str, payload: dict[str, str]) -> tuple[str, str]:
    """Build the plain-text subject and body shared by local and external delivery."""
    subject = (
        "Your synthetic review outcome"
        if template == "REVIEW_OUTCOME"
        else (
            "Verify your LoanQuality account"
            if template == "VERIFY_EMAIL"
            else "Reset your LoanQuality password"
        )
    )
    if template == "REVIEW_OUTCOME":
        body = (
            "LoanQuality AI synthetic demonstration.\n\n"
            f"Application: {payload['application_id']}\n"
            f"Outcome: {payload['outcome']}\n"
            f"Reason: {payload['reason_code']}\n"
            "This synthetic demonstration is not a credit offer.\n"
        )
    elif template == "REVIEW_EVIDENCE_REQUEST":
        body = (
            "LoanQuality AI synthetic demonstration.\n\n"
            f"Application: {payload['application_id']}\n"
            f"Request: {payload['request_id']}\n"
            f"Document category: {payload['document_type']}\n"
            f"Instruction: {payload['public_instruction']}\n"
            f"Expires: {payload['expires_at']}\n"
            "Check current request status before responding. "
            "Requests may close or be cancelled.\n"
            "This synthetic demonstration is not a credit offer.\n"
        )
    else:
        body = (
            "LoanQuality AI notification.\n\n"
            f"Purpose: {template}\n"
            f"Token: {payload.get('token', '')}\n"
            f"Expires: {payload['expires_at']}\n"
        )
    return subject, body


class ResendMailbox:
    """Deliver encrypted outbox notifications through Resend's HTTPS API."""

    def __init__(self, api_key: str, from_address: str) -> None:
        self._api_key = api_key
        self._from_address = from_address

    def deliver(
        self,
        notification_id: UUID,
        recipient: str,
        template: str,
        payload: dict[str, str],
    ) -> None:
        _validate_payload(payload, template)
        subject, body = _message_content(template, payload)
        response = httpx.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
                "Idempotency-Key": f"loanquality-notification-{notification_id}",
                "User-Agent": "loanquality-api",
            },
            json={
                "from": self._from_address,
                "to": [recipient],
                "subject": subject,
                "text": body,
            },
            timeout=10.0,
        )
        response.raise_for_status()


@dataclass(frozen=True)
class _Claim:
    identifier: UUID
    claim_id: UUID
    recipient: str
    template: str
    encrypted: str


class MailDispatcher:
    """Claim briefly, write outside the transaction, then acknowledge the same claim."""

    def __init__(
        self,
        session_factory: SessionFactory,
        settings: AuthSettings,
        mailbox: DeliveryMailbox,
    ) -> None:
        self.sessions = session_factory
        self.security = Security(settings)
        self.mailbox = mailbox

    def _claim(self, identifier: UUID, *, force: bool) -> _Claim | None:
        now = datetime.now(UTC)
        with self.sessions() as session, session.begin():
            notification = session.scalar(
                select(Notification)
                .where(Notification.id == identifier)
                .with_for_update(skip_locked=True)
            )
            if notification is None or notification.status in {"SENT", "FAILED"}:
                return None
            if notification.status == "SENDING" and (
                notification.lease_until is None or notification.lease_until > now
            ):
                return None
            if not force and notification.next_attempt_at > now:
                return None
            if notification.attempts >= 5 or notification.payload_encrypted is None:
                notification.status = "FAILED"
                notification.claim_id = None
                notification.lease_until = None
                notification.last_error_code = (
                    "ATTEMPTS_EXHAUSTED" if notification.attempts >= 5 else "PAYLOAD_UNAVAILABLE"
                )
                return None
            claim_id = uuid4()
            notification.status = "SENDING"
            notification.attempts += 1
            notification.claim_id = claim_id
            notification.lease_until = now + timedelta(seconds=60)
            notification.last_error_code = None
            return _Claim(
                notification.id,
                claim_id,
                notification.recipient,
                notification.template,
                notification.payload_encrypted,
            )

    def _finish(
        self,
        claim: _Claim,
        error: str | None = None,
        *,
        terminal: bool = False,
        discard_payload: bool = False,
    ) -> bool:
        now = datetime.now(UTC)
        with self.sessions() as session, session.begin():
            notification = session.scalar(
                select(Notification).where(Notification.id == claim.identifier).with_for_update()
            )
            if (
                notification is None
                or notification.status != "SENDING"
                or notification.claim_id != claim.claim_id
            ):
                return False
            notification.claim_id = None
            notification.lease_until = None
            notification.last_error_code = error
            if error is None:
                notification.status = "SENT"
                notification.sent_at = now
                notification.payload_encrypted = None
                return True
            notification.status = "FAILED" if terminal or notification.attempts >= 5 else "PENDING"
            notification.next_attempt_at = now + timedelta(
                seconds=min(3600, 30 * 2 ** (notification.attempts - 1))
            )
            if discard_payload:
                notification.payload_encrypted = None
            return False

    def send(self, notification_id: UUID, *, force: bool = False) -> bool:
        """Return true on acknowledged delivery; failures retain only fixed error codes."""
        try:
            claim = self._claim(notification_id, force=force)
            if claim is None:
                return False
            try:
                payload = self.security.decrypt_payload(claim.encrypted)
                expired = _validate_payload(payload, claim.template) <= datetime.now(UTC)
            except (ValueError, TypeError, KeyError):
                return self._finish(claim, "INVALID_PAYLOAD", terminal=True, discard_payload=True)
            if expired:
                return self._finish(claim, "TOKEN_EXPIRED", terminal=True, discard_payload=True)
            try:
                self.mailbox.deliver(claim.identifier, claim.recipient, claim.template, payload)
            except Exception:
                # Provider/file errors must not undo an already committed account transaction.
                return self._finish(claim, "DELIVERY_FAILED")
            return self._finish(claim)
        except SQLAlchemyError:
            # An expired lease can be reclaimed after a failed acknowledgement or connection.
            return False
