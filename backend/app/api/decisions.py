"""Explicit assessment submission, assigned recovery, policy publication and simulation."""

import copy
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import Field, model_validator
from sqlalchemy import select, text

from app.api.dependencies import AuthDependencies
from app.api.loans import IDEMPOTENCY_PARAMETER, REVISION_PARAMETER, _idempotency_key, _version
from app.core.kyc_config import KycSettings
from app.models import AuditLog
from app.models.decisions import (
    DecisionExecution,
    DecisionPolicy,
    DecisionProviderAttempt,
    LoanDecision,
)
from app.schemas.loans import LoanBody, LoanSubmit
from app.services.authentication import AuthError, AuthService, Principal
from app.services.decision_engine import (
    ALGORITHM_VERSION,
    DecisionFacts,
    Policy,
    evaluate,
    validate_publication,
)
from app.services.decisions import DecisionService, public_decision
from app.services.loans import LoanService
from app.services.review_projection import current_public_resolution


class PublishPolicy(LoanBody):
    definition: dict[str, Any] = Field(max_length=4)

    @model_validator(mode="after")
    def bounded(self) -> "PublishPolicy":
        if len(json.dumps(self.definition)) > 32768:
            raise ValueError("The candidate policy exceeds its size bound.")
        Policy.model_validate_json(json.dumps(self.definition))
        return self


class Simulation(PublishPolicy):
    facts: DecisionFacts


def decision_router(dependencies: AuthDependencies, settings: KycSettings) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["synthetic decisions"])
    get_service, current_principal, bound_principal = (
        dependencies.get_service,
        dependencies.current_principal,
        dependencies.bound_principal,
    )

    def response(
        request: Request, data: object, status: int = 200, headers: dict[str, str] | None = None
    ) -> JSONResponse:
        body = {"data": data, "request_id": request.state.request_id}
        if status == 503:
            body["error"] = {
                "code": "assessment_unavailable",
                "message": "Assessment could not complete. Inspect its status before recovery.",
            }
        return JSONResponse(content=body, status_code=status, headers=headers)

    def run(
        request: Request,
        auth: AuthService,
        principal: Principal,
        app_id: UUID,
        body: LoanSubmit | None,
    ) -> JSONResponse:
        try:
            result = DecisionService(auth, settings, request.state.request_id).start(
                principal, app_id, _version(request), _idempotency_key(request), body
            )
            auth.session.commit()
        except AuthError as error:
            if error.persist_changes:
                auth.session.commit()
            else:
                auth.session.rollback()
            raise
        return response(
            request,
            result.payload,
            result.http_status,
            {"ETag": f'"{result.version}"', "Idempotent-Replayed": str(result.replayed).lower()},
        )

    @router.post(
        "/loans/{application_id}/submit-assessment",
        openapi_extra={"parameters": [REVISION_PARAMETER, IDEMPOTENCY_PARAMETER]},
    )
    def submit(
        application_id: UUID,
        body: LoanSubmit,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        return run(request, auth, principal, application_id, body)

    @router.post(
        "/decisions/{application_id}/evaluate",
        openapi_extra={"parameters": [REVISION_PARAMETER, IDEMPOTENCY_PARAMETER]},
    )
    def recover(
        application_id: UUID,
        body: LoanBody,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        return run(request, auth, principal, application_id, None)

    @router.get("/loans/{application_id}/decision")
    def own_decision(
        application_id: UUID,
        request: Request,
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        current = auth.require_permission(principal, "loan:read_own", lock=True)
        loan = LoanService(auth)._owned(current, application_id, lock=True)
        decision = auth.session.scalar(
            select(LoanDecision).where(LoanDecision.application_id == application_id)
        )
        data = {
            "application_id": str(loan.id),
            "application_status": loan.status,
            "assessment_available": decision is not None,
            "decision": public_decision(decision) if decision else None,
            "manual_resolution": current_public_resolution(auth.session, loan),
        }
        auth.session.commit()
        return response(request, data, headers={"ETag": f'"{loan.row_version}"'})

    @router.get("/decisions/{application_id}/evidence")
    def assigned_evidence(
        application_id: UUID,
        request: Request,
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        _, loan = DecisionService(auth, settings, request.state.request_id)._access(
            principal, application_id, False
        )
        runs = list(
            auth.session.scalars(
                select(DecisionExecution)
                .where(DecisionExecution.application_id == application_id)
                .order_by(DecisionExecution.created_at.desc(), DecisionExecution.id.desc())
                .limit(20)
            )
        )
        data = [
            {
                "id": str(item.id),
                "status": item.status,
                "input_snapshot": item.input_snapshot,
                "evidence": item.evidence,
                "correlation_id": item.correlation_id,
                "lease_expires_at": item.lease_expires_at.isoformat(),
                "attempts": [
                    {
                        "provider_kind": attempt.provider_kind,
                        "number": attempt.attempt_number,
                        "code": attempt.code,
                        "outcome": attempt.outcome,
                        "http_status": attempt.http_status,
                        "duration_ms": attempt.duration_ms,
                        "correlation_id": attempt.correlation_id,
                    }
                    for attempt in auth.session.scalars(
                        select(DecisionProviderAttempt)
                        .where(DecisionProviderAttempt.execution_id == item.id)
                        .order_by(DecisionProviderAttempt.created_at, DecisionProviderAttempt.id)
                    )
                ],
            }
            for item in runs
        ]
        decision = auth.session.scalar(
            select(LoanDecision).where(LoanDecision.application_id == application_id)
        )
        result = {
            "application": {
                "id": str(loan.id),
                "status": loan.status,
                "row_version": loan.row_version,
            },
            "executions": data,
            "decision_snapshot": decision.snapshot if decision else None,
        }
        auth.session.commit()
        return response(request, result, headers={"ETag": f'"{loan.row_version}"'})

    @router.get("/policies")
    def policies(
        request: Request,
        page: int = Query(default=1, ge=1, le=1000000),
        principal: Principal = Depends(current_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        permission = (
            "policy:manage" if "policy:manage" in principal.permissions else "policy:simulate"
        )
        auth.require_permission(principal, permission)
        rows = auth.session.scalars(
            select(DecisionPolicy)
            .order_by(DecisionPolicy.version.desc())
            .offset((page - 1) * 20)
            .limit(20)
        )
        data = {
            "items": [
                {
                    "id": str(row.id),
                    "definition": row.definition,
                    "checksum": row.checksum,
                    "effective_from": row.effective_from.isoformat(),
                    "author_id": str(row.author_id) if row.author_id else None,
                }
                for row in rows
            ],
            "page": page,
            "page_size": 20,
        }
        auth.session.commit()
        return response(request, data)

    @router.post("/policies/simulate")
    def simulate(
        body: Simulation,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        auth.require_permission(principal, "policy:simulate")
        result = evaluate(Policy.model_validate_json(json.dumps(body.definition)), body.facts)
        auth.session.commit()
        return response(
            request,
            {
                "mode": "SIMULATION",
                "persisted_live_decision": False,
                "facts_source": "HYPOTHETICAL_OPERATOR_INPUT",
                "result": result,
            },
        )

    @router.post("/policies", openapi_extra={"parameters": [IDEMPOTENCY_PARAMETER]})
    def publish(
        body: PublishPolicy,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        current = auth.require_permission(principal, "policy:manage", lock=True)
        key = _idempotency_key(request)
        policy = Policy.model_validate_json(json.dumps(body.definition))
        try:
            validate_publication(policy)
        except ValueError:
            raise AuthError(
                422, "invalid_policy", "Approval policies require compatible rejection guards."
            ) from None
        digest = policy.checksum
        old = auth.session.scalar(
            select(DecisionPolicy).where(
                DecisionPolicy.author_id == current.user_id,
                DecisionPolicy.idempotency_key == key,
            )
        )
        if old:
            if old.checksum != digest:
                raise AuthError(409, "idempotency_conflict", "This key belongs to another policy.")
            auth.session.commit()
            return response(
                request,
                {
                    "id": str(old.id),
                    "definition": copy.deepcopy(old.definition),
                    "checksum": old.checksum,
                    "effective_from": old.effective_from.astimezone(UTC).isoformat(),
                },
                201,
                {"Idempotent-Replayed": "true"},
            )
        # Serialize publication across different authorized actors without granting
        # UPDATE on immutable published versions. Intervals are [start,next start).
        auth.session.execute(text("SELECT pg_advisory_xact_lock(481, 8)"))
        latest = auth.session.scalar(
            select(DecisionPolicy).order_by(DecisionPolicy.version.desc()).limit(1)
        )
        if latest is None or policy.version != latest.version + 1:
            raise AuthError(409, "policy_version_conflict", "Publish the next policy version.")
        effective = max(datetime.now(UTC), latest.effective_from + timedelta(microseconds=1))
        row = DecisionPolicy(
            id=uuid4(),
            code=policy.code,
            version=policy.version,
            checksum=digest,
            definition=policy.model_dump(mode="json"),
            effective_from=effective,
            author_id=current.user_id,
            idempotency_key=key,
        )
        auth.session.add(row)
        auth.session.add(
            AuditLog(
                actor_id=current.user_id,
                event_name="policy.published",
                target_type="decision_policy",
                target_id=row.id,
                request_id=request.state.request_id,
                details={"version": policy.version, "checksum": digest},
            )
        )
        data = {
            "id": str(row.id),
            "definition": row.definition,
            "checksum": digest,
            "effective_from": effective.isoformat(),
        }
        auth.session.commit()
        return response(request, data, 201, {"Idempotent-Replayed": "false"})

    @router.post("/decisions/{application_id}/replay")
    def replay(
        application_id: UUID,
        body: LoanBody,
        request: Request,
        principal: Principal = Depends(bound_principal),
        auth: AuthService = Depends(get_service),
    ) -> JSONResponse:
        auth.require_permission(principal, "policy:simulate")
        DecisionService(auth, settings, request.state.request_id)._access(
            principal, application_id, False
        )
        stored = auth.session.scalar(
            select(LoanDecision).where(LoanDecision.application_id == application_id)
        )
        if stored is None:
            raise AuthError(404, "not_found", "No completed decision was found.")
        original = stored.snapshot["result"]
        if original["algorithm_version"] != ALGORITHM_VERSION:
            raise AuthError(
                409, "unsupported_algorithm", "This historical algorithm is unavailable."
            )
        result = evaluate(
            Policy.model_validate_json(json.dumps(stored.snapshot["policy"])),
            DecisionFacts.model_validate_json(json.dumps(original["facts"])),
        )
        matches = result == original
        auth.session.commit()
        return response(
            request,
            {
                "mode": "HISTORICAL_REPLAY",
                "persisted_live_decision": False,
                "decision_id": str(stored.id),
                "matches_original": matches,
                "result": result,
            },
        )

    return router
