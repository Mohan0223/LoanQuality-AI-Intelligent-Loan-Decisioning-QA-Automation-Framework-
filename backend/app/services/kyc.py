"""Owned synthetic evidence and durable, fenced synchronous verification.

Ordinary methods leave commit to their API caller. Verification deliberately
commits its claim and each provider attempt before its bounded external phase;
no actor/loan/case lock is held while calling the mock provider.
"""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID, uuid4

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import defer

from app.core.kyc_config import KycSettings
from app.models import AuditLog, IdempotencyRequest, LoanApplication, LoanProduct, User
from app.models.kyc import (
    KycCase,
    KycDocument,
    KycProviderAttempt,
    KycVerification,
    MockProviderControl,
    SyntheticIdentityClaim,
)
from app.schemas.kyc import DocumentMetadata
from app.services.authentication import AuthError, AuthService, Principal
from app.services.kyc_io import DocumentError, generate_template, validate_upload
from app.services.loans import LoanService
from app.services.mock_providers import (
    ProviderAttempt,
    ProviderReport,
    ProviderRunner,
)


@dataclass(frozen=True)
class KycResult:
    payload: dict[str, object]
    version: int
    http_status: int = 200
    replayed: bool = False


def _iso(value: datetime | None) -> str | None:
    return value.astimezone(UTC).isoformat() if value else None


class KycService:
    def __init__(self, auth: AuthService, settings: KycSettings, request_id: str) -> None:
        self.auth, self.session, self.settings = auth, auth.session, settings
        self.request_id = request_id
        self.loans = LoanService(auth, request_id)
        self.cipher = Fernet(settings.document_key.get_secret_value().encode())
        self.runner = ProviderRunner(
            settings.provider_timeout_seconds,
            settings.provider_max_attempts,
            settings.provider_backoff_seconds,
        )

    @staticmethod
    def _now() -> datetime:
        return datetime.now(UTC)

    def _audit(
        self, principal: Principal, event: str, target: UUID, details: dict[str, object]
    ) -> None:
        self.session.add(
            AuditLog(
                actor_id=principal.user_id,
                event_name=event,
                target_type="kyc_application",
                target_id=target,
                request_id=self.request_id,
                details=details,
            )
        )

    def _access(
        self,
        principal: Principal,
        application_id: UUID,
        *,
        lock: bool = False,
        mutable: bool = False,
    ) -> tuple[Principal, LoanApplication]:
        try:
            current = self.auth.require_permission(principal, "kyc:manage_own", lock=lock)
            if "APPLICANT" not in current.roles:
                raise AuthError(403, "forbidden", "This action is not permitted.")
        except AuthError as error:
            if error.status_code == 403:
                self._audit(principal, "kyc.permission_denied", application_id, {})
                raise AuthError(
                    403, "forbidden", "This action is not permitted.", persist_changes=True
                ) from None
            raise
        loan = self.loans._owned(current, application_id, lock=lock)
        if mutable and loan.status not in {"DRAFT", "SUBMITTED"}:
            raise AuthError(
                409, "invalid_transition", "This application cannot change its KYC evidence."
            )
        return current, loan

    def authorize(self, principal: Principal, application_id: UUID, mutable: bool = False) -> None:
        self._access(principal, application_id, mutable=mutable)

    def _case(
        self, application_id: UUID, *, lock: bool = False, create: bool = False
    ) -> KycCase | None:
        query = select(KycCase).where(KycCase.application_id == application_id)
        if lock:
            query = query.with_for_update()
        case = self.session.scalar(query.execution_options(populate_existing=True))
        if case is None and create:
            case = KycCase(
                application_id=application_id,
                row_version=1,
                evidence_version=0,
                status="NOT_SUBMITTED",
                created_at=self._now(),
                updated_at=self._now(),
            )
            self.session.add(case)
            self.session.flush()
        return case

    def _documents(self, application_id: UUID) -> list[KycDocument]:
        return list(
            self.session.scalars(
                select(KycDocument)
                .options(defer(KycDocument.encrypted_content, raiseload=True))
                .where(KycDocument.application_id == application_id)
                .order_by(KycDocument.version, KycDocument.id)
            )
        )

    @staticmethod
    def _current(documents: list[KycDocument]) -> list[KycDocument]:
        latest = {document.document_type: document for document in documents}
        return sorted(latest.values(), key=lambda document: document.document_type)

    def _latest(self, application_id: UUID, evidence_version: int) -> KycVerification | None:
        return self.session.scalar(
            select(KycVerification)
            .where(
                KycVerification.application_id == application_id,
                KycVerification.evidence_version == evidence_version,
            )
            .order_by(KycVerification.started_revision.desc())
            .limit(1)
        )

    def _required(self, loan: LoanApplication) -> list[str]:
        selected = (
            loan.submission_snapshot.get("loan_product") if loan.submission_snapshot else None
        )
        if isinstance(selected, dict) and isinstance(selected.get("required_document_types"), list):
            return sorted(str(item) for item in selected["required_document_types"])
        product = (
            self.session.get(LoanProduct, loan.loan_product_id) if loan.loan_product_id else None
        )
        return (
            sorted(product.required_document_types)
            if product
            else ["ADDRESS_PROOF", "INCOME_PROOF", "SYNTHETIC_IDENTITY"]
        )

    def _document_view(self, document: KycDocument, current_ids: set[UUID]) -> dict[str, object]:
        expired = document.expires_on < self._now().date()
        return {
            "id": str(document.id),
            "application_id": str(document.application_id),
            "document_type": document.document_type,
            "version": document.version,
            "format": document.format,
            "media_type": document.media_type,
            "download_name": document.download_name,
            "size_bytes": document.size_bytes,
            "sha256": document.sha256,
            "synthetic_identity_reference": document.synthetic_identity_reference,
            "expires_on": document.expires_on.isoformat(),
            "created_at": _iso(document.created_at),
            "is_current": document.id in current_ids,
            "is_expired": expired,
            "content_available": document.purged_at is None and not expired,
        }

    def _verification_view(self, record: KycVerification) -> dict[str, object]:
        attempts = list(
            self.session.scalars(
                select(KycProviderAttempt)
                .where(KycProviderAttempt.verification_id == record.id)
                .order_by(KycProviderAttempt.attempt_number)
            )
        )
        return {
            "id": str(record.id),
            "status": record.status,
            "evidence_version": record.evidence_version,
            "started_revision": record.started_revision,
            "reason_codes": list(record.reason_codes),
            "provider_reference": record.provider_reference,
            "provider_version": record.provider_version,
            "created_at": _iso(record.created_at),
            "completed_at": _iso(record.completed_at),
            "lease_expires_at": _iso(record.lease_expires_at),
            "attempt_count": len(attempts),
            "correlation_id": record.correlation_id,
            "attempts": [
                {
                    "number": item.attempt_number,
                    "outcome": item.outcome,
                    "code": item.code,
                    "http_status": item.http_status,
                    "duration_ms": item.duration_ms,
                    "correlation_id": item.correlation_id,
                }
                for item in attempts
            ],
        }

    def _view(
        self, principal: Principal, loan: LoanApplication, case: KycCase | None
    ) -> dict[str, object]:
        documents = self._current(self._documents(loan.id))
        current_ids = {document.id for document in documents}
        required = self._required(loan)
        latest = self._latest(loan.id, case.evidence_version) if case else None
        recorded = case.status if case else "NOT_SUBMITTED"
        effective = recorded
        expired = any(document.expires_on < self._now().date() for document in documents)
        lease_expired = bool(
            latest and latest.status == "PENDING" and latest.lease_expires_at <= self._now()
        )
        if expired:
            effective = "EXPIRED"
        elif lease_expired:
            effective = "SERVICE_UNAVAILABLE"
        mutable = loan.status in {"DRAFT", "SUBMITTED"}
        return {
            "application_id": str(loan.id),
            "loan_status": loan.status,
            "row_version": case.row_version if case else 0,
            "evidence_version": case.evidence_version if case else 0,
            "status": effective,
            "recorded_status": recorded,
            "current_verification": self._verification_view(latest) if latest else None,
            "documents": {
                "items": [self._document_view(document, current_ids) for document in documents],
                "total": len(documents),
            },
            "required_document_types": required,
            "missing_document_types": sorted(
                set(required) - {document.document_type for document in documents}
            ),
            "assessment_available": False,
            "capabilities": {
                "can_upload": mutable,
                "can_verify": mutable and latest is None,
                "can_retry": mutable
                and bool(latest and (latest.status == "SERVICE_UNAVAILABLE" or lease_expired)),
            },
            "limits": {
                "max_file_bytes": self.settings.max_file_bytes,
                "allowed_formats": ["pdf", "png", "jpeg"],
                "max_documents": self.settings.max_documents_per_application,
            },
            "default_identity_reference": "SYN-ID-" + principal.user_id.hex.upper(),
            "default_expires_on": (self._now().date() + timedelta(days=365)).isoformat(),
        }

    def status(self, principal: Principal, application_id: UUID) -> KycResult:
        current, loan = self._access(principal, application_id, lock=True)
        case = self._case(application_id, lock=True)
        return KycResult(self._view(current, loan, case), case.row_version if case else 0)

    def list_documents(
        self, principal: Principal, application_id: UUID, page: int = 1, page_size: int = 20
    ) -> dict[str, object]:
        self._access(principal, application_id)
        self.loans._page(page, page_size)
        documents = self._documents(application_id)
        current_ids = {document.id for document in self._current(documents)}
        ordered = sorted(documents, key=lambda document: document.version, reverse=True)
        return {
            "items": [
                self._document_view(document, current_ids)
                for document in ordered[(page - 1) * page_size : page * page_size]
            ],
            "total": len(documents),
            "page": page,
            "page_size": page_size,
        }

    def template(
        self, principal: Principal, application_id: UUID, metadata: DocumentMetadata
    ) -> tuple[bytes, str, str]:
        self._access(principal, application_id)
        content = generate_template(
            application_id,
            metadata.document_type,
            metadata.synthetic_identity_reference,
            metadata.expires_on,
            metadata.format,
            self.settings.raw_key,
        )
        media = {"pdf": "application/pdf", "png": "image/png", "jpeg": "image/jpeg"}[
            metadata.format
        ]
        return (
            content,
            media,
            f"SYN-{metadata.document_type.lower()}-{uuid4().hex[:8]}.{metadata.format}",
        )

    @staticmethod
    def _expected(case: KycCase | None, expected: int) -> None:
        LoanService._expected(case.row_version if case else 0, expected)

    @staticmethod
    def _hash(scope: str, payload: dict[str, object]) -> str:
        return hashlib.sha256(
            json.dumps(
                {"scope": scope, "body": payload}, sort_keys=True, separators=(",", ":")
            ).encode()
        ).hexdigest()

    def upload(
        self,
        principal: Principal,
        application_id: UUID,
        metadata: DocumentMetadata,
        filename: str,
        content_type: str,
        content: bytes,
        expected_version: int,
        key: str,
    ) -> KycResult:
        current, loan = self._access(principal, application_id, lock=True)
        scope = f"kyc.upload:{application_id}"
        digest = self._hash(
            scope,
            {
                **metadata.model_dump(mode="json"),
                "sha256": hashlib.sha256(content).hexdigest(),
                "filename": filename,
                "content_type": content_type,
            },
        )
        saved = self.session.scalar(
            select(IdempotencyRequest).where(
                IdempotencyRequest.actor_id == current.user_id,
                IdempotencyRequest.request_scope == scope,
                IdempotencyRequest.idempotency_key == key,
            )
        )
        if saved:
            if saved.request_hash != digest:
                raise AuthError(
                    409,
                    "idempotency_conflict",
                    "This request reference was already used for different data.",
                )
            return KycResult(
                copy.deepcopy(saved.response_json), saved.response_version, saved.http_status, True
            )
        if loan.status not in {"DRAFT", "SUBMITTED"}:
            raise AuthError(
                409, "invalid_transition", "This application cannot change its KYC evidence."
            )
        case = self._case(application_id, lock=True)
        self._expected(case, expected_version)
        validated = validate_upload(
            content,
            filename,
            content_type,
            application_id,
            metadata.document_type,
            metadata.synthetic_identity_reference,
            metadata.expires_on,
            self.settings.raw_key,
            self.settings.max_file_bytes,
        )
        if validated.format != metadata.format:
            raise DocumentError(
                415, "unsupported_document_type", "The document format does not match its metadata."
            )
        documents = self._documents(application_id)
        if len(documents) >= self.settings.max_documents_per_application:
            raise AuthError(
                409, "document_limit_reached", "This application has reached its document limit."
            )
        if any(
            document.sha256 == validated.sha256 and document.document_type == metadata.document_type
            for document in documents
        ):
            raise AuthError(
                409, "duplicate_document", "This synthetic document is already recorded."
            )
        if case is None:
            case = self._case(application_id, create=True)
            assert case is not None
        else:
            case.row_version += 1
        case.evidence_version += 1
        case.status, case.updated_at = "PENDING", self._now()
        identifier = uuid4()
        document = KycDocument(
            id=identifier,
            application_id=application_id,
            document_type=metadata.document_type,
            version=case.evidence_version,
            synthetic_identity_reference=metadata.synthetic_identity_reference,
            expires_on=metadata.expires_on,
            format=validated.format,
            media_type=validated.media_type,
            download_name=f"SYN-{identifier}.{validated.download_extension}",
            size_bytes=validated.size_bytes,
            sha256=validated.sha256,
            encrypted_content=self.cipher.encrypt(content),
            created_at=self._now(),
        )
        self.session.add(document)
        self._audit(
            current,
            "kyc.document_uploaded",
            application_id,
            {
                "document_id": str(identifier),
                "document_type": metadata.document_type,
                "evidence_version": case.evidence_version,
            },
        )
        self.session.flush()
        payload: dict[str, object] = {
            "case": self._view(current, loan, case),
            "document": self._document_view(
                document, {item.id for item in self._current(self._documents(application_id))}
            ),
            "verification": None,
        }
        self.session.add(
            IdempotencyRequest(
                id=uuid4(),
                actor_id=current.user_id,
                request_scope=scope,
                idempotency_key=key,
                request_hash=digest,
                resource_id=application_id,
                response_json=copy.deepcopy(payload),
                response_version=case.row_version,
                http_status=201,
            )
        )
        self.session.flush()
        return KycResult(payload, case.row_version, 201)

    def download(
        self, principal: Principal, application_id: UUID, document_id: UUID
    ) -> tuple[bytes, str, str]:
        self._access(principal, application_id)
        document = self.session.scalar(
            select(KycDocument).where(
                KycDocument.id == document_id, KycDocument.application_id == application_id
            )
        )
        if document is None:
            raise AuthError(404, "not_found", "The document was not found.")
        if document.expires_on < self._now().date():
            raise AuthError(410, "document_expired", "The synthetic document has expired.")
        if document.encrypted_content is None:
            raise AuthError(
                410,
                "document_unavailable",
                "This synthetic document content was retained only as metadata.",
            )
        try:
            content = self.cipher.decrypt(document.encrypted_content)
        except InvalidToken:
            raise AuthError(
                503, "document_unavailable", "The private document is unavailable."
            ) from None
        if hashlib.sha256(content).hexdigest() != document.sha256:
            raise AuthError(503, "document_unavailable", "The private document is unavailable.")
        return content, document.media_type, document.download_name

    def history(
        self, principal: Principal, application_id: UUID, page: int = 1, page_size: int = 20
    ) -> dict[str, object]:
        self._access(principal, application_id)
        self.loans._page(page, page_size)
        query = select(KycVerification).where(KycVerification.application_id == application_id)
        total = int(self.session.scalar(select(func.count()).select_from(query.subquery())) or 0)
        records = self.session.scalars(
            query.order_by(KycVerification.started_revision.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return {
            "items": [self._verification_view(record) for record in records],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def _terminal(
        self,
        principal: Principal,
        loan: LoanApplication,
        case: KycCase,
        record: KycVerification,
        status: str,
        reasons: list[str],
        *,
        update_case: bool = True,
        report: ProviderReport | None = None,
    ) -> KycResult:
        with self.session.no_autoflush:
            record.status, record.reason_codes, record.completed_at = status, reasons, self._now()
            record.http_status = 503 if status == "SERVICE_UNAVAILABLE" else 200
            if report is not None:
                record.provider_reference, record.provider_version = (
                    report.provider_reference,
                    report.provider_version,
                )
                record.attempt_count = len(report.attempts)
            if update_case:
                case.row_version += 1
                case.status, case.updated_at = status, self._now()
            record.response_version = case.row_version
            record.response_json = {
                "case": self._view(principal, loan, case),
                "document": None,
                "verification": self._verification_view(record),
            }
        self._audit(
            principal,
            "kyc.verification_completed",
            loan.id,
            {
                "verification_id": str(record.id),
                "status": status,
                "reason_codes": reasons,
                "evidence_version": record.evidence_version,
            },
        )
        self.session.flush()
        return KycResult(copy.deepcopy(record.response_json), case.row_version, record.http_status)

    @staticmethod
    def _replay_record(record: KycVerification, digest: str) -> KycResult:
        if record.request_hash != digest:
            raise AuthError(
                409,
                "idempotency_conflict",
                "This request reference was already used for different data.",
            )
        if (
            record.response_json is None
            or record.http_status is None
            or record.response_version is None
        ):
            raise AuthError(
                409,
                "verification_in_progress",
                "This check has not completed; inspect status before retrying.",
            )
        return KycResult(
            copy.deepcopy(record.response_json), record.response_version, record.http_status, True
        )

    def _attempt(self, identifier: UUID, claim: UUID, attempt: ProviderAttempt) -> None:
        record = self.session.scalar(
            select(KycVerification)
            .where(KycVerification.id == identifier)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if record is None or record.claim_token != claim or record.completed_at is not None:
            self.session.rollback()
            return
        self.session.execute(
            insert(KycProviderAttempt)
            .values(
                id=uuid4(),
                verification_id=identifier,
                attempt_number=attempt.number,
                outcome=attempt.outcome,
                code=attempt.code,
                http_status=attempt.http_status,
                duration_ms=attempt.duration_ms,
                correlation_id=record.correlation_id,
                created_at=self._now(),
            )
            .on_conflict_do_nothing(index_elements=["verification_id", "attempt_number"])
        )
        record.attempt_count = max(record.attempt_count, attempt.number)
        self.session.commit()

    def verify(
        self,
        principal: Principal,
        application_id: UUID,
        expected_version: int,
        key: str,
        retry: bool = False,
    ) -> KycResult:
        current, loan = self._access(principal, application_id, lock=True)
        digest = self._hash("kyc.verify", {"application_id": str(application_id), "retry": retry})
        existing = self.session.scalar(
            select(KycVerification).where(
                KycVerification.application_id == application_id,
                KycVerification.actor_id == current.user_id,
                KycVerification.idempotency_key == key,
            )
        )
        if existing is not None:
            return self._replay_record(existing, digest)
        if loan.status not in {"DRAFT", "SUBMITTED"}:
            raise AuthError(
                409, "invalid_transition", "This application cannot request verification."
            )
        case = self._case(application_id, lock=True)
        self._expected(case, expected_version)
        previous = self._latest(application_id, case.evidence_version) if case else None
        lease_expired = bool(
            previous and previous.status == "PENDING" and previous.lease_expires_at <= self._now()
        )
        if retry:
            if previous is None or not (previous.status == "SERVICE_UNAVAILABLE" or lease_expired):
                raise AuthError(
                    409,
                    "invalid_transition",
                    "Only an unavailable or expired check can be retried.",
                )
        elif previous is not None:
            raise AuthError(
                409,
                "verification_in_progress"
                if previous.status == "PENDING"
                else "invalid_transition",
                "Inspect the current check before requesting another one.",
            )
        if case is None:
            case = self._case(application_id, create=True)
            assert case is not None
        if lease_expired and previous is not None:
            self._terminal(
                current, loan, case, previous, "SERVICE_UNAVAILABLE", ["RECOVERY_REQUIRED"]
            )
        documents = self._current(self._documents(application_id))
        case.row_version += 1
        case.status, case.updated_at = "PENDING", self._now()
        record = KycVerification(
            id=uuid4(),
            application_id=application_id,
            actor_id=current.user_id,
            idempotency_key=key,
            request_hash=digest,
            started_revision=case.row_version,
            claim_token=uuid4(),
            lease_expires_at=self._now()
            + timedelta(seconds=self.settings.verification_lease_seconds),
            evidence_version=case.evidence_version,
            status="PENDING",
            document_snapshot=[
                {
                    "id": str(document.id),
                    "sha256": document.sha256,
                    "document_type": document.document_type,
                    "synthetic_identity_reference": document.synthetic_identity_reference,
                    "expires_on": document.expires_on.isoformat(),
                    "version": document.version,
                }
                for document in documents
            ],
            reason_codes=[],
            correlation_id=self.request_id,
            attempt_count=0,
            created_at=self._now(),
        )
        self.session.add(record)
        self._audit(
            current,
            "kyc.verification_started",
            application_id,
            {"verification_id": str(record.id), "evidence_version": case.evidence_version},
        )
        self.session.flush()
        missing = set(self._required(loan)) - {document.document_type for document in documents}
        identities = {document.synthetic_identity_reference for document in documents}
        local_status: str | None = None
        local_reasons: list[str] = []
        if missing:
            local_status, local_reasons = "MANUAL_REVIEW", ["MISSING_DOCUMENTS"]
        elif any(document.expires_on < self._now().date() for document in documents):
            local_status, local_reasons = "EXPIRED", ["DOCUMENT_EXPIRED"]
        elif any(document.purged_at is not None for document in documents):
            local_status, local_reasons = "MANUAL_REVIEW", ["DOCUMENT_CONTENT_UNAVAILABLE"]
        elif len(identities) != 1:
            local_status, local_reasons = "FAILED", ["DOCUMENT_IDENTITY_MISMATCH"]
        if local_status:
            result = self._terminal(current, loan, case, record, local_status, local_reasons)
            self.session.commit()
            return result
        identity = next(iter(identities))
        control = (
            self.session.get(MockProviderControl, (application_id, "IDENTITY"))
            if self.settings.app_env == "test"
            else None
        )
        scenario = control.scenario if control else "SUCCESS"
        facts = cast(dict[str, object] | None, copy.deepcopy(control.facts)) if control else None
        identifier, claim, evidence_version = record.id, record.claim_token, record.evidence_version
        self.session.commit()
        report = self.runner.run(
            "IDENTITY",
            identity,
            self.request_id,
            str(identifier),
            scenario=scenario,
            facts=facts,
            on_attempt=lambda attempt: self._attempt(identifier, claim, attempt),
        )
        try:
            current, loan = self._access(principal, application_id, lock=True)
        except AuthError:
            self.session.rollback()
            # Never publish provider facts after session/grant revocation. Mark
            # only this previously authorized operation as technically abandoned.
            self.session.scalar(select(User).where(User.id == principal.user_id).with_for_update())
            abandoned_loan = self.session.scalar(
                select(LoanApplication)
                .where(LoanApplication.id == application_id)
                .with_for_update()
            )
            case = self._case(application_id, lock=True)
            abandoned = self.session.get(KycVerification, identifier, populate_existing=True)
            if (
                abandoned_loan is not None
                and case is not None
                and abandoned is not None
                and abandoned.completed_at is None
            ):
                latest = self._latest(application_id, case.evidence_version)
                self._terminal(
                    principal,
                    abandoned_loan,
                    case,
                    abandoned,
                    "SERVICE_UNAVAILABLE",
                    ["AUTHORIZATION_CHANGED"],
                    update_case=bool(latest and latest.id == identifier),
                    report=report,
                )
                self.session.commit()
            raise
        case = self._case(application_id, lock=True)
        assert case is not None
        refreshed_record = self.session.get(KycVerification, identifier, populate_existing=True)
        assert refreshed_record is not None
        record = refreshed_record
        if record.completed_at is not None:
            return self._replay_record(record, digest)
        latest = self._latest(application_id, case.evidence_version)
        stale = (
            case.evidence_version != evidence_version
            or latest is None
            or latest.id != identifier
            or record.claim_token != claim
        )
        if stale:
            result = self._terminal(
                current,
                loan,
                case,
                record,
                "SERVICE_UNAVAILABLE",
                ["STALE_EVIDENCE"],
                update_case=False,
                report=report,
            )
        elif loan.status not in {"DRAFT", "SUBMITTED"}:
            result = self._terminal(
                current,
                loan,
                case,
                record,
                "SERVICE_UNAVAILABLE",
                ["APPLICATION_WITHDRAWN"],
                report=report,
            )
        elif record.lease_expires_at <= self._now():
            result = self._terminal(
                current,
                loan,
                case,
                record,
                "SERVICE_UNAVAILABLE",
                ["VERIFICATION_LEASE_EXPIRED"],
                report=report,
            )
        elif any(
            document.expires_on < self._now().date()
            for document in self._current(self._documents(application_id))
        ):
            result = self._terminal(
                current, loan, case, record, "EXPIRED", ["DOCUMENT_EXPIRED"], report=report
            )
        elif not report.success or report.facts is None:
            result = self._terminal(
                current,
                loan,
                case,
                record,
                "SERVICE_UNAVAILABLE",
                [report.reason_code or "PROVIDER_UNAVAILABLE"],
                report=report,
            )
        elif report.facts.get("synthetic_identity_reference") != identity:
            result = self._terminal(
                current,
                loan,
                case,
                record,
                "SERVICE_UNAVAILABLE",
                ["PROVIDER_SUBJECT_MISMATCH"],
                report=report,
            )
        else:
            status = str(report.facts["verification_status"])
            reasons = ["MOCK_IDENTITY_" + status]
            if status == "VERIFIED":
                self.session.execute(
                    insert(SyntheticIdentityClaim)
                    .values(
                        identity_reference=identity,
                        owner_id=current.user_id,
                        first_application_id=application_id,
                        created_at=self._now(),
                    )
                    .on_conflict_do_nothing(index_elements=["identity_reference"])
                )
                owner_id = self.session.scalar(
                    select(SyntheticIdentityClaim.owner_id).where(
                        SyntheticIdentityClaim.identity_reference == identity
                    )
                )
                if owner_id != current.user_id:
                    status, reasons = "MANUAL_REVIEW", ["DUPLICATE_SYNTHETIC_IDENTITY"]
            result = self._terminal(current, loan, case, record, status, reasons, report=report)
        self.session.commit()
        return result
