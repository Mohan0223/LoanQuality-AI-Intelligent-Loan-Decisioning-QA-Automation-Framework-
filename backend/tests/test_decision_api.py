"""Real PostgreSQL synchronous assessment, version pinning and scoped recovery."""

import json
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select
from test_authentication import AuthAPI, fixture_user, login
from test_kyc_domain import metadata, template, upload
from test_loans import anyio_backend as anyio_backend
from test_loans import api as api
from test_loans import change, complete
from test_loans import owner as owner
from test_loans import sessions as sessions

from app.core.security import Security
from app.models import LoanApplication
from app.models.decisions import (
    DecisionAssignment,
    DecisionExecution,
    DecisionProviderAttempt,
    LoanDecision,
)
from app.models.kyc import MockProviderControl
from app.services.authentication import AuthService
from app.services.decision_engine import default_policy
from app.services.loans import LoanService

pytestmark = pytest.mark.anyio


async def ready(owner: AuthAPI, verified: bool = True) -> dict[str, Any]:
    loan = await complete(owner)
    if verified:
        path = f"/api/v1/kyc/{loan['id']}"
        version = 0
        for category in ("SYNTHETIC_IDENTITY", "ADDRESS_PROOF", "INCOME_PROOF"):
            values = metadata(category, identity="SYN-ID-DECISION-FIXTURE")
            content = await template(owner.client, path, values)
            reply = await upload(owner.client, path, values, content, version)
            assert reply.status_code == 201
            version = reply.json()["data"]["case"]["row_version"]
        checked = await change(owner.client, "POST", path + "/verify", {}, version, uuid4().hex)
        assert checked.status_code == 200
    return loan


async def submit(owner: AuthAPI, loan: dict[str, Any], key: str | None = None) -> Any:
    return await change(
        owner.client,
        "POST",
        f"/api/v1/loans/{loan['id']}/submit-assessment",
        {"accepted_demo_terms": True},
        loan["row_version"],
        key or uuid4().hex,
    )


def control(
    owner: AuthAPI,
    app_id: str,
    kind: str,
    scenario: str = "SUCCESS",
    facts: dict[str, object] | None = None,
) -> None:
    with owner.sessions() as session:
        session.add(
            MockProviderControl(
                application_id=UUID(app_id), provider_kind=kind, scenario=scenario, facts=facts
            )
        )
        session.commit()


async def test_automatic_approval_uses_mock_facts_and_preserves_original_replay(
    owner: AuthAPI,
) -> None:
    loan = await ready(owner)
    key = uuid4().hex
    reply = await submit(owner, loan, key)
    assert reply.status_code == 200, reply.text
    data = reply.json()["data"]
    assert data["status"] == "APPROVED" and data["assessment_available"] is True
    assert data["assessment"]["reason_codes"] == ["APPROVED_LOW_RISK"]
    assert data["financial_profile"]["monthly_income"] == "0.00"  # declared, never verified income
    assert "definition" not in data["submission_snapshot"]["decision_policy"]
    replay = await submit(owner, loan, key)
    assert replay.status_code == 200 and replay.headers["Idempotent-Replayed"] == "true"
    assert replay.json()["data"] == data and replay.headers["ETag"] == reply.headers["ETag"]
    current = (await owner.client.get(f"/api/v1/loans/{loan['id']}")).json()["data"]
    assert current["assessment"] == data["assessment"]
    public = await owner.client.get(f"/api/v1/loans/{loan['id']}/decision")
    assert public.status_code == 200 and public.headers["Cache-Control"] == "no-store"
    assert "fraud" not in json.dumps(public.json()).lower()
    with owner.sessions() as session:
        decision = session.scalars(select(LoanDecision)).one()
        assert decision.snapshot["result"]["facts"]["monthly_income"] == "60000.00"
        assert decision.snapshot["result"]["facts"]["credit_score"] == 760
        assert session.scalar(select(func.count()).select_from(DecisionExecution)) == 1
        assert session.scalar(select(func.count()).select_from(DecisionProviderAttempt)) == 3


@pytest.mark.parametrize(
    ("verified", "score", "expected", "reason"),
    [
        (False, 500, "MANUAL_REVIEW", "KYC_INCOMPLETE"),
        (True, 599, "REJECTED", "CREDIT_SCORE_BELOW_LIMIT"),
        (True, 600, "MANUAL_REVIEW", "MEDIUM_RISK_REVIEW"),
        (True, 749, "MANUAL_REVIEW", "MEDIUM_RISK_REVIEW"),
        (True, 750, "APPROVED", "APPROVED_LOW_RISK"),
    ],
)
async def test_pipeline_priority_matrix(
    owner: AuthAPI, verified: bool, score: int, expected: str, reason: str
) -> None:
    loan = await ready(owner, verified)
    control(owner, str(loan["id"]), "CREDIT", facts={"verified_credit_score": score})
    reply = await submit(owner, loan)
    assert reply.status_code == 200, reply.text
    assert reply.json()["data"]["status"] == expected
    assert reply.json()["data"]["assessment"]["reason_codes"] == [reason]


async def test_provider_failure_persists_no_decision_and_assigned_retry_recovers(
    owner: AuthAPI,
) -> None:
    email = (await owner.client.get("/api/v1/auth/me")).json()["data"]["email"]
    loan = await ready(owner)
    control(owner, str(loan["id"]), "CREDIT", "HTTP_503")
    key = uuid4().hex
    failed = await submit(owner, loan, key)
    assert failed.status_code == 503, failed.text
    data = failed.json()["data"]
    assert data["status"] == "PROCESSING_ERROR" and data["assessment_available"] is False
    with owner.sessions() as session:
        assert session.scalar(select(func.count()).select_from(LoanDecision)) == 0
        assert session.scalar(select(func.count()).select_from(DecisionProviderAttempt)) == 3
        row = session.get(MockProviderControl, (UUID(str(loan["id"])), "CREDIT"))
        assert row is not None
        row.scenario = "SUCCESS"
        session.commit()
    denied = await change(
        owner.client,
        "POST",
        f"/api/v1/decisions/{loan['id']}/evaluate",
        {},
        data["row_version"],
        uuid4().hex,
    )
    assert denied.status_code == 403
    actor_id, actor_email = fixture_user(owner, "RISK_ANALYST")
    assert (await login(owner.client, actor_email)).status_code == 200
    unassigned = await change(
        owner.client,
        "POST",
        f"/api/v1/decisions/{loan['id']}/evaluate",
        {},
        data["row_version"],
        uuid4().hex,
    )
    assert unassigned.status_code == 404
    with owner.sessions() as session:
        session.add(DecisionAssignment(application_id=UUID(str(loan["id"])), evaluator_id=actor_id))
        session.commit()
    recovered = await change(
        owner.client,
        "POST",
        f"/api/v1/decisions/{loan['id']}/evaluate",
        {},
        data["row_version"],
        uuid4().hex,
    )
    assert recovered.status_code == 200, recovered.text
    assert recovered.json()["data"]["status"] == "APPROVED"
    evidence = await owner.client.get(f"/api/v1/decisions/{loan['id']}/evidence")
    assert evidence.status_code == 200 and len(evidence.json()["data"]["executions"]) == 2
    assert evidence.headers["ETag"] == f'"{evidence.json()["data"]["application"]["row_version"]}"'
    replayed = await change(owner.client, "POST", f"/api/v1/decisions/{loan['id']}/replay", {})
    assert replayed.status_code == 200 and replayed.json()["data"]["matches_original"] is True
    assert (await login(owner.client, email)).status_code == 200
    replay = await submit(owner, loan, key)
    assert replay.status_code == 503 and replay.json()["data"] == data
    assert (await owner.client.get(f"/api/v1/decisions/{loan['id']}/evidence")).status_code == 403


async def test_policy_publication_permission_version_replay_and_simulation(owner: AuthAPI) -> None:
    definition = default_policy().model_dump(mode="json")
    definition["version"] = 2
    assert (
        await change(
            owner.client, "POST", "/api/v1/policies", {"definition": definition}, key=uuid4().hex
        )
    ).status_code == 403
    _, email = fixture_user(owner, "ADMINISTRATOR")
    assert (await login(owner.client, email)).status_code == 200
    key = uuid4().hex
    published = await change(
        owner.client, "POST", "/api/v1/policies", {"definition": definition}, key=key
    )
    assert published.status_code == 201, published.text
    replay = await change(
        owner.client, "POST", "/api/v1/policies", {"definition": definition}, key=key
    )
    assert replay.status_code == 201 and replay.json()["data"] == published.json()["data"]
    assert replay.headers["Idempotent-Replayed"] == "true"
    assert (
        await change(
            owner.client, "POST", "/api/v1/policies", {"definition": definition}, key=uuid4().hex
        )
    ).status_code == 409
    _, analyst = fixture_user(owner, "RISK_ANALYST")
    assert (await login(owner.client, analyst)).status_code == 200
    simulated = await change(
        owner.client,
        "POST",
        "/api/v1/policies/simulate",
        {
            "definition": definition,
            "facts": {
                "credit_score": 750,
                "monthly_income": "100000.00",
                "existing_monthly_debt": "25000.00",
                "monthly_payment": "10000.00",
                "kyc_status": "VERIFIED",
                "fraud_level": "LOW",
            },
        },
    )
    assert simulated.status_code == 200, simulated.text
    assert simulated.json()["data"]["mode"] == "SIMULATION"
    assert simulated.json()["data"]["persisted_live_decision"] is False
    with owner.sessions() as session:
        assert session.scalar(select(func.count()).select_from(LoanDecision)) == 0
        assert session.scalar(select(func.count()).select_from(LoanApplication)) == 0


async def test_historical_policy_replay_survives_a_new_published_version(owner: AuthAPI) -> None:
    original_email = (await owner.client.get("/api/v1/auth/me")).json()["data"]["email"]
    loan = await ready(owner)
    key = uuid4().hex
    first = await submit(owner, loan, key)
    assert first.status_code == 200
    _, admin = fixture_user(owner, "ADMINISTRATOR")
    assert (await login(owner.client, admin)).status_code == 200
    candidate = {
        "code": "DEMO-POLICY",
        "version": 2,
        "rules": [
            {
                "id": "BR-CANDIDATE",
                "priority": 1,
                "condition": {"kind": "always"},
                "outcome": "MANUAL_REVIEW",
                "reason_code": "CANDIDATE_REVIEW",
            }
        ],
    }
    assert (
        await change(
            owner.client, "POST", "/api/v1/policies", {"definition": candidate}, key=uuid4().hex
        )
    ).status_code == 201
    analyst_id, analyst = fixture_user(owner, "RISK_ANALYST")
    with owner.sessions() as session:
        session.add(
            DecisionAssignment(application_id=UUID(str(loan["id"])), evaluator_id=analyst_id)
        )
        session.commit()
    assert (await login(owner.client, analyst)).status_code == 200
    replay = await change(owner.client, "POST", f"/api/v1/decisions/{loan['id']}/replay", {})
    assert replay.status_code == 200 and replay.json()["data"]["matches_original"] is True
    assert replay.json()["data"]["result"]["policy_version"] == 1
    assert (await login(owner.client, original_email)).status_code == 200
    old = await submit(owner, loan, key)
    assert old.json()["data"] == first.json()["data"]
    new_loan = await ready(owner)
    changed = await submit(owner, new_loan)
    assert changed.status_code == 200
    assert changed.json()["data"]["status"] == "MANUAL_REVIEW"
    assert changed.json()["data"]["assessment"]["policy_version"] == 2


async def test_old_active_list_row_does_not_acquire_a_newer_completed_outcome(
    owner: AuthAPI,
) -> None:
    loan = await ready(owner)
    completed = await submit(owner, loan)
    assert completed.status_code == 200 and completed.json()["data"]["status"] == "APPROVED"
    with owner.sessions() as session:
        current = session.get(LoanApplication, UUID(str(loan["id"])))
        assert current is not None
        session.expunge(current)
        # Model the row a list query obtained before a different transaction
        # committed finalization; its later outcome lookup sees committed data.
        current.status = "DECISION_PENDING"
        auth = AuthService(session, owner.configuration, Security(owner.configuration))
        principal = auth.authenticate(owner.client.cookies.get("lqa_access") or "")
        row = LoanService(auth)._detail(current, principal)
        assert row["status"] == "DECISION_PENDING"
        assert row["assessment_available"] is False and row["assessment"] is None
        persisted = session.get(LoanApplication, current.id)
        assert persisted is not None and persisted.status == "APPROVED"
