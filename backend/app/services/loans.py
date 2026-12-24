"""Transaction-scoped declared loan data; assessment is deliberately unavailable here."""

from __future__ import annotations

import builtins
import copy
import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import func, select

from app.models import (
    Applicant,
    ApplicationStatusHistory,
    AuditLog,
    FinancialProfile,
    IdempotencyRequest,
    LoanApplication,
    LoanDecision,
    LoanProduct,
)
from app.models.common import APPLICATION_STATES_SQL
from app.schemas.finance import CalculationRequest
from app.schemas.loans import (
    ApplicantProfilePatch,
    LoanCreate,
    LoanPatch,
    LoanSubmit,
    LoanWithdraw,
)
from app.services.authentication import AuthError, AuthService, Principal
from app.services.finance import calculate
from app.services.review_projection import current_public_resolution

PROFILE_FIELDS = (
    "date_of_birth",
    "employment_type",
    "employment_months",
    "synthetic_phone",
    "synthetic_address_reference",
)
FINANCIAL_FIELDS = (
    "monthly_income",
    "existing_monthly_debt",
    "monthly_expenses",
    "declared_credit_score",
)
STATES = frozenset(value.strip().strip("'") for value in APPLICATION_STATES_SQL.split(","))


@dataclass(frozen=True)
class LoanResult:
    payload: dict[str, object]
    version: int
    replayed: bool = False


def money(value: Decimal | None) -> str | None:
    return f"{value:.2f}" if value is not None else None


def iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


class LoanService:
    """Never commit; API callers commit success and explicitly durable denial audits."""

    def __init__(self, auth: AuthService, request_id: str | None = None) -> None:
        self.auth = auth
        self.session = auth.session
        self.request_id = request_id or str(uuid4())

    @staticmethod
    def _now() -> datetime:
        return datetime.now(UTC)

    def _audit(
        self,
        principal: Principal,
        event: str,
        target_id: UUID | None,
        request_id: str | None = None,
        details: dict[str, object] | None = None,
    ) -> None:
        self.session.add(
            AuditLog(
                actor_id=principal.user_id,
                event_name=event,
                target_type="applicant" if event.startswith("applicant.") else "loan_application",
                target_id=target_id,
                request_id=request_id or self.request_id,
                details=details or {},
            )
        )

    def _actor(self, principal: Principal, permission: str, *, lock: bool = False) -> Principal:
        try:
            current = self.auth.require_permission(principal, permission, lock=lock)
            if "APPLICANT" not in current.roles:
                raise AuthError(403, "forbidden", "This action is not permitted.")
            return current
        except AuthError as error:
            if error.status_code == 403:
                self._audit(
                    principal, "loan.permission_denied", None, details={"permission": permission}
                )
                raise AuthError(
                    403, "forbidden", "This action is not permitted.", persist_changes=True
                ) from None
            raise

    def _owned(self, principal: Principal, loan_id: UUID, *, lock: bool = False) -> LoanApplication:
        statement = (
            select(LoanApplication)
            .join(Applicant, Applicant.id == LoanApplication.applicant_id)
            .where(LoanApplication.id == loan_id, Applicant.user_id == principal.user_id)
        )
        if lock:
            statement = statement.with_for_update(of=LoanApplication)
        loan = self.session.scalar(statement.execution_options(populate_existing=True))
        if loan is None:
            self._audit(principal, "loan.access_denied", loan_id)
            raise AuthError(
                404, "not_found", "The application was not found.", persist_changes=True
            )
        return loan

    @staticmethod
    def _page(page: int, page_size: int) -> None:
        if not 1 <= page <= 1000000 or not 1 <= page_size <= 100:
            raise AuthError(422, "invalid_pagination", "Pagination is invalid.")

    def _active(self, product: LoanProduct | None) -> bool:
        now = self._now()
        return (
            product is not None
            and product.status == "PUBLISHED"
            and (
                product.effective_from <= now
                and (product.effective_to is None or now < product.effective_to)
            )
        )

    def _product(self, product_id: UUID, *, lock: bool = False) -> LoanProduct:
        statement = select(LoanProduct).where(LoanProduct.id == product_id)
        if lock:
            statement = statement.with_for_update(read=True)
        product = self.session.scalar(statement.execution_options(populate_existing=True))
        if not self._active(product) or product is None:
            raise AuthError(409, "product_unavailable", "Select a currently available product.")
        return product

    @staticmethod
    def _product_payload(product: LoanProduct) -> dict[str, object]:
        return {
            "id": str(product.id),
            "code": product.code,
            "name": product.name,
            "description": product.description,
            "version": product.version,
            "status": product.status,
            "minimum_amount": money(product.minimum_amount),
            "maximum_amount": money(product.maximum_amount),
            "minimum_tenure_months": product.minimum_tenure_months,
            "maximum_tenure_months": product.maximum_tenure_months,
            "annual_interest_rate": f"{product.annual_interest_rate:.4f}",
            "minimum_credit_score": product.minimum_credit_score,
            "required_document_types": builtins.list(product.required_document_types),
            "effective_from": iso(product.effective_from),
            "effective_to": iso(product.effective_to),
            "currency": "INR",
        }

    def list_products(
        self, principal: Principal, page: int = 1, page_size: int = 20
    ) -> dict[str, object]:
        self.auth.require_permission(principal, "product:read")
        self._page(page, page_size)
        now = self._now()
        query = select(LoanProduct).where(
            LoanProduct.status == "PUBLISHED",
            LoanProduct.effective_from <= now,
            (LoanProduct.effective_to.is_(None)) | (LoanProduct.effective_to > now),
        )
        total = int(self.session.scalar(select(func.count()).select_from(query.subquery())) or 0)
        products = self.session.scalars(
            query.order_by(LoanProduct.code, LoanProduct.version, LoanProduct.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return {
            "items": [self._product_payload(product) for product in products],
            "page": page,
            "page_size": page_size,
            "total": total,
        }

    def get_product(self, principal: Principal, product_id: UUID) -> dict[str, object]:
        self.auth.require_permission(principal, "product:read")
        try:
            return self._product_payload(self._product(product_id))
        except AuthError:
            raise AuthError(404, "not_found", "The product was not found.") from None

    def _profile(self, principal: Principal, *, create: bool = False) -> Applicant | None:
        profile = self.session.scalar(
            select(Applicant)
            .where(Applicant.user_id == principal.user_id)
            .execution_options(populate_existing=True)
        )
        if profile is None and create:
            profile = Applicant(
                id=uuid4(),
                user_id=principal.user_id,
                synthetic_reference=f"SYN-APPLICANT-{uuid4().hex.upper()}",
                row_version=1,
            )
            self.session.add(profile)
            self.session.flush()
        return profile

    @staticmethod
    def _profile_payload(profile: Applicant | None, principal: Principal) -> dict[str, object]:
        return {
            "id": str(profile.id) if profile else None,
            "row_version": profile.row_version if profile else 0,
            "full_name": principal.full_name,
            "email": principal.email,
            "synthetic_reference": profile.synthetic_reference if profile else None,
            "date_of_birth": profile.date_of_birth.isoformat()
            if profile and profile.date_of_birth
            else None,
            "employment_type": profile.employment_type if profile else None,
            "employment_months": profile.employment_months if profile else None,
            "synthetic_phone": profile.synthetic_phone if profile else None,
            "synthetic_address_reference": profile.synthetic_address_reference if profile else None,
        }

    def get_profile(self, principal: Principal) -> LoanResult:
        current = self._actor(principal, "loan:read_own")
        profile = self._profile(current)
        return LoanResult(
            self._profile_payload(profile, current), profile.row_version if profile else 0
        )

    @staticmethod
    def _expected(actual: int, expected: int) -> None:
        if actual != expected:
            raise AuthError(
                409, "revision_conflict", "The record changed. Reload its current revision."
            )

    def update_profile(
        self,
        principal: Principal,
        body: ApplicantProfilePatch,
        expected_version: int,
        request_id: str,
    ) -> LoanResult:
        current = self._actor(principal, "profile:manage_own", lock=True)
        profile = self._profile(current)
        self._expected(profile.row_version if profile else 0, expected_version)
        created = profile is None
        if profile is None:
            profile = self._profile(current, create=True)
        assert profile is not None
        for name in body.model_fields_set:
            setattr(profile, name, getattr(body, name))
        if not created:
            profile.row_version += 1
        self._audit(
            current,
            "applicant.profile_updated",
            profile.id,
            request_id,
            {"fields": sorted(body.model_fields_set), "row_version": profile.row_version},
        )
        self.session.flush()
        return LoanResult(self._profile_payload(profile, current), profile.row_version)

    def _financial(self, loan: LoanApplication, *, create: bool = False) -> FinancialProfile | None:
        financial = self.session.scalar(
            select(FinancialProfile)
            .where(FinancialProfile.application_id == loan.id)
            .execution_options(populate_existing=True)
        )
        if financial is None and create:
            financial = FinancialProfile(id=uuid4(), application_id=loan.id)
            self.session.add(financial)
        return financial

    @staticmethod
    def _financial_payload(financial: FinancialProfile | None) -> dict[str, object]:
        return {
            "monthly_income": money(financial.monthly_income) if financial else None,
            "existing_monthly_debt": money(financial.existing_monthly_debt) if financial else None,
            "monthly_expenses": money(financial.monthly_expenses) if financial else None,
            "declared_credit_score": financial.declared_credit_score if financial else None,
        }

    def _detail(self, loan: LoanApplication, principal: Principal) -> dict[str, object]:
        profile = self.session.get(Applicant, loan.applicant_id)
        product = (
            self.session.get(LoanProduct, loan.loan_product_id) if loan.loan_product_id else None
        )
        financial = self._financial(loan)
        snapshot = copy.deepcopy(loan.submission_snapshot)
        if snapshot is not None and isinstance(snapshot.get("decision_policy"), dict):
            pinned_policy = snapshot["decision_policy"]
            assert isinstance(pinned_policy, dict)
            snapshot["decision_policy"] = {
                "id": pinned_policy["id"],
                "version": pinned_policy["definition"]["version"],
                "checksum": pinned_policy["checksum"],
            }
        person = self._profile_payload(profile, principal)
        selected = self._product_payload(product) if product else None
        declared = self._financial_payload(financial)
        if snapshot is not None:
            frozen_person, frozen_product, frozen_financial = (
                snapshot.get("applicant_profile"),
                snapshot.get("loan_product"),
                snapshot.get("financial_profile"),
            )
            if isinstance(frozen_person, dict):
                person = frozen_person
            if isinstance(frozen_product, dict):
                selected = frozen_product
            if isinstance(frozen_financial, dict):
                declared = frozen_financial
        from app.services.decisions import public_decision

        # List rows may have been read before a concurrent finalization committed.
        # Immutable outcomes are relevant only after this row's own state reached
        # a decided/withdrawn checkpoint; do not mix an older active row with a
        # newer outcome obtained by a later READ COMMITTED statement.
        decision = (
            self.session.scalar(select(LoanDecision).where(LoanDecision.application_id == loan.id))
            if loan.status in {"APPROVED", "REJECTED", "MANUAL_REVIEW", "WITHDRAWN"}
            else None
        )
        return {
            "id": str(loan.id),
            "application_number": loan.application_number,
            "status": loan.status,
            "row_version": loan.row_version,
            "loan_product": selected,
            "applicant_profile": person,
            "financial_profile": declared,
            "requested_amount": money(loan.requested_amount),
            "tenure_months": loan.tenure_months,
            "purpose": loan.purpose,
            "synthetic_kyc_reference": loan.synthetic_kyc_reference,
            "submitted_at": iso(loan.submitted_at),
            "accepted_terms_at": iso(loan.accepted_terms_at),
            "created_at": iso(loan.created_at),
            "updated_at": iso(loan.updated_at),
            "submission_snapshot": snapshot,
            "assessment_available": decision is not None,
            "assessment": public_decision(decision) if decision else None,
            "manual_resolution": current_public_resolution(self.session, loan),
        }

    @staticmethod
    def _calculate_detail(detail: dict[str, object]) -> dict[str, object]:
        product = detail.get("loan_product")
        finances = detail.get("financial_profile")
        if not isinstance(product, dict) or not isinstance(finances, dict):
            raise AuthError(422, "incomplete_calculation", "Save the required calculation inputs.")
        fields = ("monthly_income", "existing_monthly_debt", "monthly_expenses")
        if any(finances.get(name) is None for name in fields):
            raise AuthError(422, "incomplete_calculation", "Save the required calculation inputs.")
        try:
            body = CalculationRequest.model_validate(
                {
                    "principal": detail.get("requested_amount"),
                    "tenure_months": detail.get("tenure_months"),
                    "annual_interest_rate": product.get("annual_interest_rate"),
                    **{name: finances.get(name) for name in fields},
                }
            )
        except ValidationError:
            raise AuthError(
                422, "incomplete_calculation", "Save the required calculation inputs."
            ) from None
        return calculate(
            body.principal,
            body.annual_interest_rate,
            body.tenure_months,
            body.monthly_income,
            body.existing_monthly_debt,
            body.monthly_expenses,
            body.processing_fee_percent,
        )

    def calculation(
        self, principal: Principal, loan_id: UUID
    ) -> tuple[dict[str, object], str, int, int, bool]:
        # Share the established actor->loan->product lock order so concurrent saves
        # cannot combine an older loan revision with newer financial inputs.
        current = self._actor(principal, "loan:read_own", lock=True)
        loan = self._owned(current, loan_id, lock=True)
        snapshot = loan.submission_snapshot
        stored = snapshot.get("financial_calculation") if snapshot else None
        if snapshot is None:
            if loan.loan_product_id is None:
                raise AuthError(
                    422, "incomplete_calculation", "Save the required calculation inputs."
                )
            product = self._product(loan.loan_product_id, lock=True)
            if self._bounds(loan, product):
                raise AuthError(422, "validation_error", "Review the selected product limits.")
            source = "SAVED_DRAFT"
        else:
            source = (
                "FROZEN_SUBMISSION" if isinstance(stored, dict) else "LEGACY_SUBMISSION_RECOMPUTED"
            )
        detail = self._detail(loan, current)
        selected = detail.get("loan_product")
        if not isinstance(selected, dict) or not isinstance(selected.get("version"), int):
            raise AuthError(409, "calculation_unavailable", "The saved product is unavailable.")
        result = (
            copy.deepcopy(stored) if isinstance(stored, dict) else self._calculate_detail(detail)
        )
        return result, source, loan.row_version, selected["version"], isinstance(stored, dict)

    def _history(
        self,
        principal: Principal,
        loan: LoanApplication,
        source: str | None,
        reason: str,
        request_id: str,
        reason_text: str | None = None,
    ) -> None:
        self.session.add(
            ApplicationStatusHistory(
                id=uuid4(),
                application_id=loan.id,
                from_status=source,
                to_status=loan.status,
                actor_id=principal.user_id,
                reason_code=reason,
                reason_text=reason_text,
                request_id=request_id,
                occurred_at=self._now(),
            )
        )

    @staticmethod
    def _hash(scope: str, body: LoanCreate | LoanSubmit) -> str:
        canonical = json.dumps(
            {"scope": scope, "body": body.model_dump(mode="json")},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _replay(self, principal: Principal, scope: str, key: str, digest: str) -> LoanResult | None:
        saved = self.session.scalar(
            select(IdempotencyRequest).where(
                IdempotencyRequest.actor_id == principal.user_id,
                IdempotencyRequest.request_scope == scope,
                IdempotencyRequest.idempotency_key == key,
            )
        )
        if saved is None:
            return None
        self._owned(principal, saved.resource_id)
        if saved.request_hash != digest:
            raise AuthError(409, "idempotency_conflict", "This key was used for different input.")
        return LoanResult(copy.deepcopy(saved.response_json), saved.response_version, True)

    def _remember(
        self,
        principal: Principal,
        scope: str,
        key: str,
        digest: str,
        loan: LoanApplication,
        result: LoanResult,
        status: int,
    ) -> None:
        self.session.add(
            IdempotencyRequest(
                id=uuid4(),
                actor_id=principal.user_id,
                request_scope=scope,
                idempotency_key=key,
                request_hash=digest,
                resource_id=loan.id,
                response_json=copy.deepcopy(result.payload),
                response_version=result.version,
                http_status=status,
            )
        )
        self.session.flush()

    def create(
        self, principal: Principal, body: LoanCreate, key: str, request_id: str
    ) -> LoanResult:
        current = self._actor(principal, "loan:create", lock=True)
        digest = self._hash("loan.create", body)
        replay = self._replay(current, "loan.create", key, digest)
        if replay is not None:
            return replay
        if body.loan_product_id is not None:
            self._product(body.loan_product_id, lock=True)
        profile = self._profile(current, create=True)
        assert profile is not None
        identifier = uuid4()
        loan = LoanApplication(
            id=identifier,
            applicant_id=profile.id,
            application_number=f"LQA-{identifier.hex.upper()}",
            loan_product_id=body.loan_product_id,
            status="DRAFT",
            row_version=1,
        )
        self.session.add(loan)
        self.session.flush()
        self._financial(loan, create=True)
        self._history(current, loan, None, "APPLICATION_CREATED", request_id)
        self._audit(current, "loan.created", loan.id, request_id, {"row_version": 1})
        self.session.flush()
        result = LoanResult(self._detail(loan, current), loan.row_version)
        self._remember(current, "loan.create", key, digest, loan, result, 201)
        return result

    def get(self, principal: Principal, loan_id: UUID) -> LoanResult:
        current = self._actor(principal, "loan:read_own", lock=True)
        loan = self._owned(current, loan_id, lock=True)
        return LoanResult(self._detail(loan, current), loan.row_version)

    def list(
        self,
        principal: Principal,
        page: int = 1,
        page_size: int = 20,
        status: str | None = None,
        search: str | None = None,
    ) -> dict[str, object]:
        current = self._actor(principal, "loan:read_own")
        self._page(page, page_size)
        if status is not None and status not in STATES:
            raise AuthError(422, "invalid_filter", "The status filter is invalid.")
        query = select(LoanApplication).join(Applicant).where(Applicant.user_id == current.user_id)
        if status is not None:
            query = query.where(LoanApplication.status == status)
        if search and search.strip():
            query = query.where(
                LoanApplication.application_number.contains(search.strip().upper(), autoescape=True)
            )
        total = int(self.session.scalar(select(func.count()).select_from(query.subquery())) or 0)
        loans = self.session.scalars(
            query.order_by(LoanApplication.created_at.desc(), LoanApplication.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return {
            "items": [self._detail(loan, current) for loan in loans],
            "page": page,
            "page_size": page_size,
            "total": total,
        }

    @staticmethod
    def _draft(loan: LoanApplication) -> None:
        if loan.status != "DRAFT":
            raise AuthError(409, "invalid_transition", "Only a draft can be edited or submitted.")

    @staticmethod
    def _bounds(
        loan: LoanApplication, product: LoanProduct | None
    ) -> builtins.list[dict[str, object]]:
        errors: builtins.list[dict[str, object]] = []
        if (
            product is not None
            and loan.requested_amount is not None
            and not (product.minimum_amount <= loan.requested_amount <= product.maximum_amount)
        ):
            errors.append(
                {
                    "field": "requested_amount",
                    "code": "product_bounds",
                    "message": "The amount is outside the product limits.",
                }
            )
        if (
            product is not None
            and loan.tenure_months is not None
            and not (
                product.minimum_tenure_months <= loan.tenure_months <= product.maximum_tenure_months
            )
        ):
            errors.append(
                {
                    "field": "tenure_months",
                    "code": "product_bounds",
                    "message": "The tenure is outside the product limits.",
                }
            )
        return errors

    def update(
        self,
        principal: Principal,
        loan_id: UUID,
        body: LoanPatch,
        expected_version: int,
        request_id: str,
    ) -> LoanResult:
        current = self._actor(principal, "loan:update_own", lock=True)
        loan = self._owned(current, loan_id, lock=True)
        self._expected(loan.row_version, expected_version)
        self._draft(loan)
        if "loan_product_id" in body.model_fields_set and body.loan_product_id is not None:
            self._product(body.loan_product_id, lock=True)
        for name in body.model_fields_set - {"financial_profile"}:
            setattr(loan, name, getattr(body, name))
        if "financial_profile" in body.model_fields_set:
            financial = self._financial(loan, create=True)
            assert financial is not None
            names = (
                body.financial_profile.model_fields_set
                if body.financial_profile
                else FINANCIAL_FIELDS
            )
            for name in names:
                setattr(
                    financial,
                    name,
                    getattr(body.financial_profile, name) if body.financial_profile else None,
                )
        product = (
            self.session.get(LoanProduct, loan.loan_product_id) if loan.loan_product_id else None
        )
        if self._bounds(loan, product):
            raise AuthError(422, "validation_error", "Review the product amount and tenure limits.")
        loan.row_version += 1
        loan.updated_at = self._now()
        self._audit(
            current,
            "loan.draft_updated",
            loan.id,
            request_id,
            {"fields": sorted(body.model_fields_set), "row_version": loan.row_version},
        )
        self.session.flush()
        return LoanResult(self._detail(loan, current), loan.row_version)

    def _validation(
        self, loan: LoanApplication, *, lock_product: bool = False
    ) -> builtins.list[dict[str, object]]:
        errors: builtins.list[dict[str, object]] = []

        def required(field: str) -> None:
            errors.append(
                {"field": field, "code": "required", "message": "This field is required."}
            )

        if loan.status != "DRAFT":
            errors.append(
                {
                    "field": "status",
                    "code": "invalid_transition",
                    "message": "Only a draft can be submitted.",
                }
            )
        profile = self.session.get(Applicant, loan.applicant_id)
        for name in PROFILE_FIELDS:
            if profile is None or getattr(profile, name) is None:
                required(f"applicant_profile.{name}")
        if profile is not None:
            try:
                ApplicantProfilePatch.model_validate(
                    {name: getattr(profile, name) for name in PROFILE_FIELDS}
                )
            except ValidationError:
                errors.append(
                    {
                        "field": "applicant_profile",
                        "code": "validation_error",
                        "message": "Review the age and synthetic applicant references.",
                    }
                )
        financial = self._financial(loan)
        for name in FINANCIAL_FIELDS:
            if financial is None or getattr(financial, name) is None:
                required(f"financial_profile.{name}")
        for name in (
            "loan_product_id",
            "requested_amount",
            "tenure_months",
            "purpose",
            "synthetic_kyc_reference",
        ):
            if getattr(loan, name) is None:
                required(name)
        product = None
        if loan.loan_product_id is not None:
            try:
                product = self._product(loan.loan_product_id, lock=lock_product)
            except AuthError:
                errors.append(
                    {
                        "field": "loan_product_id",
                        "code": "product_unavailable",
                        "message": "Select a currently available product.",
                    }
                )
        errors.extend(self._bounds(loan, product))
        return errors

    def validate(self, principal: Principal, loan_id: UUID) -> dict[str, object]:
        current = self._actor(principal, "loan:read_own")
        errors = self._validation(self._owned(current, loan_id))
        return {"valid": not errors, "errors": errors}

    def history(
        self, principal: Principal, loan_id: UUID, page: int = 1, page_size: int = 20
    ) -> dict[str, object]:
        current = self._actor(principal, "loan:read_own")
        self._page(page, page_size)
        self._owned(current, loan_id)
        query = select(ApplicationStatusHistory).where(
            ApplicationStatusHistory.application_id == loan_id
        )
        total = int(self.session.scalar(select(func.count()).select_from(query.subquery())) or 0)
        rows = self.session.scalars(
            query.order_by(ApplicationStatusHistory.occurred_at, ApplicationStatusHistory.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return {
            "items": [
                {
                    "id": str(row.id),
                    "from_status": row.from_status,
                    "to_status": row.to_status,
                    "actor_id": str(row.actor_id) if row.actor_id else None,
                    "reason_code": row.reason_code,
                    "reason_text": row.reason_text,
                    "occurred_at": iso(row.occurred_at),
                    "request_id": row.request_id,
                }
                for row in rows
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def submit(
        self,
        principal: Principal,
        loan_id: UUID,
        body: LoanSubmit,
        key: str,
        expected_version: int,
        request_id: str,
    ) -> LoanResult:
        current = self._actor(principal, "loan:submit_own", lock=True)
        loan = self._owned(current, loan_id, lock=True)
        scope = f"loan.submit:{loan_id}"
        digest = self._hash(scope, body)
        replay = self._replay(current, scope, key, digest)
        if replay is not None:
            return replay
        self._expected(loan.row_version, expected_version)
        self._draft(loan)
        errors = self._validation(loan, lock_product=True)
        if errors:
            raise AuthError(
                422, "incomplete_application", "Complete the required application fields."
            )
        now = self._now()
        product = self.session.get(LoanProduct, loan.loan_product_id)
        assert product is not None
        profile = self.session.get(Applicant, loan.applicant_id)
        submission: dict[str, object] = {
            "schema_version": 2,
            "recorded_at": now.isoformat(),
            "applicant_profile": self._profile_payload(profile, current),
            "loan_product": self._product_payload(product),
            "financial_profile": self._financial_payload(self._financial(loan)),
            "requested_amount": money(loan.requested_amount),
            "tenure_months": loan.tenure_months,
            "purpose": loan.purpose,
            "synthetic_kyc_reference": loan.synthetic_kyc_reference,
        }
        submission["financial_calculation"] = self._calculate_detail(
            {
                "loan_product": submission["loan_product"],
                "financial_profile": submission["financial_profile"],
                "requested_amount": submission["requested_amount"],
                "tenure_months": submission["tenure_months"],
            }
        )
        # Assign the complete JSON once. A query/autoflush followed by a nested
        # JSON mutation would not mark SQLAlchemy's plain JSONB value dirty.
        loan.submission_snapshot = submission
        loan.status = "SUBMITTED"
        loan.submitted_at = now
        loan.accepted_terms_at = now
        loan.updated_at = now
        loan.row_version += 1
        self._history(current, loan, "DRAFT", "APPLICATION_SUBMITTED", request_id)
        self._audit(
            current,
            "loan.submitted",
            loan.id,
            request_id,
            {"row_version": loan.row_version, "assessment_available": False},
        )
        self.session.flush()
        result = LoanResult(self._detail(loan, current), loan.row_version)
        self._remember(current, scope, key, digest, loan, result, 200)
        return result

    def withdraw(
        self,
        principal: Principal,
        loan_id: UUID,
        body: LoanWithdraw,
        expected_version: int,
        request_id: str,
    ) -> LoanResult:
        current = self._actor(principal, "loan:withdraw_own", lock=True)
        loan = self._owned(current, loan_id, lock=True)
        self._expected(loan.row_version, expected_version)
        if loan.status not in {"DRAFT", "SUBMITTED", "MANUAL_REVIEW"}:
            raise AuthError(409, "invalid_transition", "This application cannot be withdrawn.")
        previous = loan.status
        loan.status = "WITHDRAWN"
        loan.row_version += 1
        loan.updated_at = self._now()
        self._history(current, loan, previous, "OWNER_WITHDRAWAL", request_id, body.reason)
        self._audit(
            current,
            "loan.withdrawn",
            loan.id,
            request_id,
            {"row_version": loan.row_version, "reason_code": "OWNER_WITHDRAWAL"},
        )
        self.session.flush()
        return LoanResult(self._detail(loan, current), loan.row_version)
