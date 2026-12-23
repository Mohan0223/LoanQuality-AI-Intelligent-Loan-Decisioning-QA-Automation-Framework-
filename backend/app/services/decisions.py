"""Synchronous mock assessment with durable claims, checkpoints and private evidence."""

import copy
import hashlib
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from functools import partial
from typing import Any, cast
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import select

from app.core.kyc_config import KycSettings
from app.models import Applicant, LoanApplication, User
from app.models.decisions import (
    DecisionAssignment,
    DecisionExecution,
    DecisionPolicy,
    DecisionProviderAttempt,
    LoanDecision,
)
from app.models.kyc import MockProviderControl
from app.schemas.loans import LoanSubmit
from app.services.authentication import AuthError, AuthService, Principal
from app.services.decision_engine import (
    DecisionFacts,
    Policy,
    Risk,
    fraud_assessment,
    snapshot,
    validate_publication,
)
from app.services.finance import calculate
from app.services.kyc import KycResult, KycService
from app.services.loans import LoanService
from app.services.mock_providers import ProviderAttempt

ACTIVE_STATES = {"VALIDATING", "KYC_PENDING", "RISK_ASSESSMENT", "FRAUD_CHECK", "DECISION_PENDING"}


def public_decision(decision: LoanDecision) -> dict[str, object]:
    result = decision.snapshot["result"]
    facts = result["facts"]
    return {
        "id": str(decision.id),
        "execution_id": str(decision.execution_id),
        "outcome": decision.outcome,
        "reason_codes": result["reason_codes"],
        "policy_code": result["policy_code"],
        "policy_version": result["policy_version"],
        "policy_checksum": result["policy_checksum"],
        "algorithm_version": result["algorithm_version"],
        "evaluated_at": decision.snapshot["evaluated_at"],
        "assessed_values": {
            "mock_credit_score": facts["credit_score"],
            "mock_monthly_income": facts["monthly_income"],
            "declared_existing_debt": facts["existing_monthly_debt"],
            "monthly_payment": facts["monthly_payment"],
            "projected_dti_exact": result["projected_dti_exact"],
            "kyc_status": facts["kyc_status"],
        },
        "disclaimer": "Synthetic educational assessment, not a loan offer or real identity check.",
    }


class DecisionService:
    def __init__(self, auth: AuthService, settings: KycSettings, request_id: str) -> None:
        self.auth, self.session, self.settings = auth, auth.session, settings
        self.request_id = request_id
        self.loans = LoanService(auth, request_id)
        self.kyc = KycService(auth, settings, request_id)

    @staticmethod
    def now() -> datetime:
        return datetime.now(UTC)

    def _access(
        self, principal: Principal, app_id: UUID, own: bool
    ) -> tuple[Principal, LoanApplication]:
        permission = "loan:submit_own" if own else "decision:evaluate"
        current = self.auth.require_permission(principal, permission, lock=True)
        if own:
            return current, self.loans._owned(current, app_id, lock=True)
        loan = self.session.scalar(
            select(LoanApplication)
            .where(LoanApplication.id == app_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if loan is None:
            raise AuthError(404, "not_found", "The assigned application was not found.")
        assignment = self.session.get(DecisionAssignment, app_id, populate_existing=True)
        if (
            "RISK_ANALYST" not in current.roles
            or assignment is None
            or assignment.evaluator_id != current.user_id
        ):
            raise AuthError(404, "not_found", "The assigned application was not found.")
        return current, loan

    def _transition(
        self, principal: Principal, loan: LoanApplication, state: str, reason: str
    ) -> None:
        previous = loan.status
        loan.status, loan.updated_at = state, self.now()
        loan.row_version += 1
        self.loans._history(principal, loan, previous, reason, self.request_id)
        self.loans._audit(
            principal,
            "decision.checkpoint",
            loan.id,
            self.request_id,
            {"state": state, "reason_code": reason},
        )

    @staticmethod
    def _replay(run: DecisionExecution, digest: str) -> KycResult:
        if run.request_hash != digest:
            raise AuthError(409, "idempotency_conflict", "This key belongs to another request.")
        if run.completed_at is None:
            raise AuthError(
                409, "evaluation_in_progress", "Inspect the active evaluation before retrying."
            )
        assert run.response_json is not None and run.response_version is not None
        assert run.http_status is not None
        return KycResult(
            copy.deepcopy(run.response_json), run.response_version, run.http_status, True
        )

    def _policy(self) -> DecisionPolicy:
        row = self.session.scalar(
            select(DecisionPolicy)
            .where(DecisionPolicy.effective_from <= self.now())
            .order_by(DecisionPolicy.effective_from.desc())
            .limit(1)
        )
        if row is None:
            raise AuthError(503, "policy_unavailable", "No active validated policy is available.")
        try:
            policy = Policy.model_validate_json(json.dumps(row.definition))
            validate_publication(policy)
        except (ValidationError, ValueError):
            raise AuthError(
                503, "policy_unavailable", "The policy snapshot could not be verified."
            ) from None
        if policy.checksum != row.checksum or policy.version != row.version:
            raise AuthError(503, "policy_unavailable", "The policy snapshot could not be verified.")
        return row

    def _finish(
        self,
        principal: Principal,
        loan: LoanApplication,
        run: DecisionExecution,
        decision: LoanDecision | None,
        reason: str,
        *,
        update_loan: bool = True,
    ) -> KycResult:
        if update_loan:
            self._transition(
                principal, loan, decision.outcome if decision else "PROCESSING_ERROR", reason
            )
        run.status, run.completed_at = ("COMPLETED" if decision else "FAILED"), self.now()
        run.http_status = 200 if decision else 503
        if decision:
            self.session.add(decision)
        with self.session.no_autoflush:
            payload = self.loans._detail(loan, principal)
            payload["assessment_available"] = decision is not None
            payload["assessment"] = public_decision(decision) if decision else None
            payload["execution"] = {
                "id": str(run.id),
                "status": run.status,
                "reason_code": reason,
                "correlation_id": run.correlation_id,
            }
            run.response_json, run.response_version = copy.deepcopy(payload), loan.row_version
        self.session.flush()
        self.session.commit()
        return KycResult(payload, loan.row_version, run.http_status)

    def _failure(self, principal: Principal, run_id: UUID, reason: str) -> KycResult:
        self.session.rollback()
        # This previously authorized claim may be abandoned even after its actor's
        # session/grant was revoked. Never use abandonment to publish provider facts.
        self.session.scalar(select(User).where(User.id == principal.user_id).with_for_update())
        run = self.session.get(DecisionExecution, run_id, populate_existing=True)
        assert run is not None
        loan = self.session.scalar(
            select(LoanApplication)
            .where(LoanApplication.id == run.application_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        assert loan is not None
        run = self.session.get(DecisionExecution, run_id, populate_existing=True)
        assert run is not None
        if run.completed_at is not None:
            return self._replay(run, run.request_hash)
        return self._finish(
            principal, loan, run, None, reason, update_loan=loan.status in ACTIVE_STATES
        )

    def _checkpoint(
        self, principal: Principal, run_id: UUID, claim: UUID, own: bool, state: str
    ) -> tuple[LoanApplication, DecisionExecution]:
        row = self.session.get(DecisionExecution, run_id, populate_existing=True)
        assert row is not None
        current, loan = self._access(principal, row.application_id, own)
        run = self.session.get(DecisionExecution, run_id, populate_existing=True)
        assert run is not None
        if (
            run.status != "RUNNING"
            or run.claim_token != claim
            or run.lease_expires_at <= self.now()
        ):
            raise AuthError(
                409, "execution_claim_expired", "The execution claim is no longer active."
            )
        if loan.status not in ACTIVE_STATES:
            raise AuthError(
                409, "invalid_transition", "This application cannot complete evaluation."
            )
        if loan.status != state:
            self._transition(current, loan, state, "ASSESSMENT_" + state)
        self.session.commit()
        return loan, run

    def _attempt(self, run_id: UUID, claim: UUID, kind: str, attempt: ProviderAttempt) -> None:
        run = self.session.scalar(
            select(DecisionExecution).where(DecisionExecution.id == run_id).with_for_update()
        )
        if run is None or run.status != "RUNNING" or run.claim_token != claim:
            self.session.rollback()
            return
        self.session.add(
            DecisionProviderAttempt(
                execution_id=run_id,
                provider_kind=kind,
                attempt_number=attempt.number,
                outcome=attempt.outcome,
                code=attempt.code,
                http_status=attempt.http_status,
                duration_ms=attempt.duration_ms,
                correlation_id=self.request_id,
            )
        )
        self.session.commit()

    def start(
        self,
        principal: Principal,
        app_id: UUID,
        expected: int,
        key: str,
        body: LoanSubmit | None = None,
    ) -> KycResult:
        own = body is not None
        current, loan = self._access(principal, app_id, own)
        digest = hashlib.sha256(
            json.dumps(
                {
                    "application_id": str(app_id),
                    "submission": own,
                    "terms": body.accepted_demo_terms if body else None,
                },
                sort_keys=True,
            ).encode()
        ).hexdigest()
        existing = self.session.scalar(
            select(DecisionExecution).where(
                DecisionExecution.actor_id == current.user_id,
                DecisionExecution.application_id == app_id,
                DecisionExecution.idempotency_key == key,
            )
        )
        if existing is not None:
            return self._replay(existing, digest)
        self.loans._expected(loan.row_version, expected)
        active = self.session.scalar(
            select(DecisionExecution).where(
                DecisionExecution.application_id == app_id, DecisionExecution.status == "RUNNING"
            )
        )
        if active is not None:
            if own or active.lease_expires_at > self.now():
                raise AuthError(409, "evaluation_in_progress", "An evaluation is already active.")
            # An assigned evaluator explicitly recovers a stranded claim. Its old
            # response remains a durable 503; a later old provider cannot finalize.
            self._finish(current, loan, active, None, "EXPIRED_EXECUTION_RECOVERED")
            current, loan = self._access(principal, app_id, own)
        if not own and loan.status not in {"SUBMITTED", "PROCESSING_ERROR"}:
            raise AuthError(
                409, "invalid_transition", "Only a stranded or failed application can recover."
            )
        policy_row = self._policy()
        policy_id, definition = policy_row.id, copy.deepcopy(policy_row.definition)
        if own:
            assert body is not None
            internal_key = hashlib.sha256(("decision-submit:" + key).encode()).hexdigest()
            submitted = self.loans.submit(
                current, app_id, body, internal_key, expected, self.request_id
            )
            if submitted.replayed:
                raise AuthError(
                    409, "invalid_transition", "Inspect the existing recorded submission."
                )
            loan.submission_snapshot = {
                **cast(dict[str, Any], loan.submission_snapshot),
                "decision_policy": {
                    "id": str(policy_id),
                    "definition": definition,
                    "checksum": policy_row.checksum,
                },
            }
        elif loan.submission_snapshot and "decision_policy" in loan.submission_snapshot:
            pinned = cast(dict[str, Any], loan.submission_snapshot["decision_policy"])
            policy_id, definition = UUID(pinned["id"]), copy.deepcopy(pinned["definition"])
        elif not own:
            first_execution = self.session.scalar(
                select(DecisionExecution)
                .where(DecisionExecution.application_id == app_id)
                .order_by(DecisionExecution.created_at, DecisionExecution.id)
                .limit(1)
            )
            if first_execution is not None:
                policy_id = first_execution.policy_id
                definition = copy.deepcopy(first_execution.input_snapshot["policy"])
        self._transition(current, loan, "VALIDATING", "ASSESSMENT_STARTED")
        run = DecisionExecution(
            id=uuid4(),
            application_id=app_id,
            actor_id=current.user_id,
            policy_id=policy_id,
            idempotency_key=key,
            request_hash=digest,
            status="RUNNING",
            claim_token=uuid4(),
            lease_expires_at=self.now()
            + timedelta(seconds=self.settings.verification_lease_seconds),
            input_snapshot={
                "submission": copy.deepcopy(loan.submission_snapshot),
                "policy": definition,
            },
            evidence={},
            correlation_id=self.request_id,
        )
        self.session.add(run)
        self.session.flush()
        run_id, claim = run.id, run.claim_token
        self.session.commit()
        try:
            return self._run(current, app_id, run_id, claim, own)
        except AuthError as error:
            result = self._failure(
                current,
                run_id,
                "AUTHORIZATION_CHANGED"
                if error.status_code in {401, 403, 404}
                else "EXECUTION_FENCED",
            )
            if error.status_code in {401, 403, 404}:
                raise
            return result

    def _run(
        self, principal: Principal, app_id: UUID, run_id: UUID, claim: UUID, own: bool
    ) -> KycResult:
        loan, run = self._checkpoint(principal, run_id, claim, own, "KYC_PENDING")
        _, loan = self._access(principal, app_id, own)
        # KYC is read for the applicant owner, not borrowed as an evaluator grant.
        owner_id = self.session.scalar(
            select(Applicant.user_id).where(Applicant.id == loan.applicant_id)
        )
        assert owner_id is not None
        case = self.kyc._case(app_id, lock=True)
        documents = self.kyc._current(self.kyc._documents(app_id))
        kyc_status = case.status if case else "NOT_SUBMITTED"
        if any(document.expires_on < self.now().date() for document in documents):
            kyc_status = "EXPIRED"
        latest_verification = self.kyc._latest(app_id, case.evidence_version) if case else None
        if (
            latest_verification
            and latest_verification.status == "PENDING"
            and latest_verification.lease_expires_at <= self.now()
        ):
            kyc_status = "SERVICE_UNAVAILABLE"
        if kyc_status == "VERIFIED" and any(
            document.purged_at is not None for document in documents
        ):
            kyc_status = "MANUAL_REVIEW"
        kyc_pin = {
            "status": kyc_status,
            "evidence_version": case.evidence_version if case else 0,
            "case_revision": case.row_version if case else 0,
            "verification_id": str(latest_verification.id) if latest_verification else None,
            "document_ids": [str(document.id) for document in documents],
            "provider_subject_reference": documents[0].synthetic_identity_reference
            if documents and len({item.synthetic_identity_reference for item in documents}) == 1
            else "SYN-ID-" + app_id.hex.upper(),
        }
        run.evidence = {"kyc": kyc_pin, "providers": {}}
        input_data = copy.deepcopy(run.input_snapshot)
        self.session.commit()
        if kyc_status == "SERVICE_UNAVAILABLE":
            return self._failure(principal, run_id, "KYC_DATA_UNAVAILABLE")
        provider_facts: dict[str, dict[str, object]] = {}
        for kind, stage in (
            ("CREDIT", "RISK_ASSESSMENT"),
            ("INCOME", "RISK_ASSESSMENT"),
            ("FRAUD", "FRAUD_CHECK"),
        ):
            _, run = self._checkpoint(principal, run_id, claim, own, stage)
            control = (
                self.session.get(MockProviderControl, (app_id, kind))
                if self.settings.app_env == "test"
                else None
            )
            scenario = control.scenario if control else "SUCCESS"
            controlled_facts = (
                cast(dict[str, object] | None, copy.deepcopy(control.facts)) if control else None
            )
            self.session.commit()
            report = self.kyc.runner.run(
                cast(Any, kind),
                str(kyc_pin["provider_subject_reference"]),
                self.request_id,
                str(run_id),
                scenario=scenario,
                facts=controlled_facts,
                on_attempt=partial(self._attempt, run_id, claim, kind),
            )
            _, run = self._checkpoint(principal, run_id, claim, own, stage)
            evidence = copy.deepcopy(run.evidence)
            evidence["providers"][kind] = {
                "success": report.success,
                "facts": report.facts,
                "provider_reference": report.provider_reference,
                "provider_version": report.provider_version,
                "reason_code": report.reason_code,
            }
            run.evidence = evidence
            self.session.commit()
            if not report.success or report.facts is None:
                return self._failure(principal, run_id, kind + "_DATA_UNAVAILABLE")
            provider_facts[kind] = report.facts
        loan, run = self._checkpoint(principal, run_id, claim, own, "DECISION_PENDING")
        # Reacquire actor/loan before case locks after the checkpoint's commit.
        current, loan = self._access(principal, app_id, own)
        latest_case = self.kyc._case(app_id, lock=True)
        stale = (latest_case.evidence_version if latest_case else 0) != kyc_pin["evidence_version"]
        stale = stale or (latest_case.row_version if latest_case else 0) != kyc_pin["case_revision"]
        expired_now = any(
            document.expires_on < self.now().date()
            for document in self.kyc._current(self.kyc._documents(app_id))
        )
        stale = stale or (expired_now and kyc_pin["status"] != "EXPIRED")
        refreshed_run = self.session.get(DecisionExecution, run_id, populate_existing=True)
        assert refreshed_run is not None
        run = refreshed_run
        if (
            run.status != "RUNNING"
            or run.claim_token != claim
            or run.lease_expires_at <= self.now()
        ):
            raise AuthError(409, "execution_claim_expired", "This claim cannot publish a decision.")
        submission = input_data["submission"]
        product = submission["loan_product"]
        if product["minimum_credit_score"] != 600:
            return self._failure(current, run_id, "PRODUCT_POLICY_INCOMPATIBLE")
        calculated = calculate(
            Decimal(submission["requested_amount"]),
            Decimal(product["annual_interest_rate"]),
            submission["tenure_months"],
        )
        payment = cast(dict[str, object], calculated["summary"])["emi"]
        fraud = provider_facts["FRAUD"]
        indicators = list(cast(list[str], fraud["indicators"]))
        frozen_phone = submission["applicant_profile"].get("synthetic_phone")
        if frozen_phone and self.session.scalar(
            select(Applicant.id)
            .where(Applicant.synthetic_phone == frozen_phone, Applicant.user_id != owner_id)
            .limit(1)
        ):
            indicators.append("SHARED_CONTACT")
        latest_check = (
            self.kyc._latest(app_id, latest_case.evidence_version) if latest_case else None
        )
        if latest_check and "DUPLICATE_SYNTHETIC_IDENTITY" in latest_check.reason_codes:
            indicators.append("DUPLICATE_SYNTHETIC_IDENTITY")
        baseline = fraud_assessment(tuple(indicators), cast(Risk, fraud["level"]))
        facts = DecisionFacts.model_validate(
            {
                "credit_score": provider_facts["CREDIT"]["verified_credit_score"],
                "monthly_income": provider_facts["INCOME"]["verified_monthly_income"],
                "existing_monthly_debt": submission["financial_profile"]["existing_monthly_debt"],
                "monthly_payment": payment,
                "kyc_status": kyc_pin["status"],
                "fraud_level": baseline["level"],
                "stale_required_evidence": stale,
            }
        )
        saved = snapshot(
            Policy.model_validate_json(json.dumps(input_data["policy"])), facts, self.now()
        )
        saved["source_execution_id"] = str(run_id)
        saved["product"] = product
        saved["fraud_assessment"] = baseline
        saved["provenance"] = {
            "credit_income_fraud": "CONTROLLED_MOCK_PROVIDER",
            "existing_debt": "FROZEN_APPLICANT_DECLARATION",
            "payment": "SERVER_FROZEN_PRODUCT_CALCULATION",
        }
        result = cast(dict[str, Any], saved["result"])
        if result["outcome"] is None:
            return self._failure(current, run_id, "TECHNICAL_PROCESSING_ERROR")
        decision = LoanDecision(
            id=uuid4(),
            application_id=app_id,
            execution_id=run_id,
            policy_id=run.policy_id,
            outcome=result["outcome"],
            snapshot=saved,
        )
        return self._finish(current, loan, run, decision, str(result["reason_codes"][0]))
