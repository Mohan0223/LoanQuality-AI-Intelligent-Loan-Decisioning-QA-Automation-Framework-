"""Independent decision-table expectations over live HTTP and guarded PostgreSQL."""

from uuid import uuid4

import psycopg
import pytest
from clients.api import ready, sign_in, write
from fixtures.http import assert_status
from fixtures.http import isolated_auth_target as isolated_auth_target
from fixtures.kyc import set_provider_scenario

pytestmark = [pytest.mark.api, pytest.mark.database]


@pytest.mark.parametrize(
    ("verified", "score", "income", "fraud", "outcome", "reason"),
    [
        (True, 750, "60000.00", "LOW", "APPROVED", "APPROVED_LOW_RISK"),
        (True, 749, "60000.00", "LOW", "MANUAL_REVIEW", "MEDIUM_RISK_REVIEW"),
        (True, 600, "60000.00", "LOW", "MANUAL_REVIEW", "MEDIUM_RISK_REVIEW"),
        (True, 599, "60000.00", "LOW", "REJECTED", "CREDIT_SCORE_BELOW_LIMIT"),
        (False, 500, "60000.00", "LOW", "MANUAL_REVIEW", "KYC_INCOMPLETE"),
        (True, 500, "60000.00", "HIGH", "MANUAL_REVIEW", "FRAUD_REVIEW_REQUIRED"),
        (True, 800, "0.00", "LOW", "MANUAL_REVIEW", "ZERO_INCOME_REVIEW"),
        (True, 800, "30000.00", "LOW", "REJECTED", "PROJECTED_DTI_ABOVE_LIMIT"),
    ],
)
def test_independent_decision_matrix_and_persisted_facts(
    isolated_auth_target, database_connection, verified, score, income, fraud, outcome, reason
):
    client, path, loan = ready(isolated_auth_target, verified)
    for kind, facts in (
        ("CREDIT", {"verified_credit_score": score}),
        ("INCOME", {"verified_monthly_income": income}),
        ("FRAUD", {"level": fraud, "indicators": []}),
    ):
        set_provider_scenario(
            database_connection, loan["id"], isolated_auth_target[1], "SUCCESS", kind, facts
        )
    key = uuid4().hex
    reply = write(
        client,
        "POST",
        path + "/submit-assessment",
        {"accepted_demo_terms": True},
        loan["row_version"],
        key,
    )
    assert_status(reply, 200)
    data = reply.json()["data"]
    assert data["status"] == outcome and data["assessment"]["reason_codes"] == [reason]
    assert data["assessment_available"] is True
    replay = write(
        client,
        "POST",
        path + "/submit-assessment",
        {"accepted_demo_terms": True},
        loan["row_version"],
        key,
    )
    assert replay.json()["data"] == data and replay.headers["Idempotent-Replayed"] == "true"
    record = database_connection.execute(
        "SELECT snapshot FROM loan_decisions WHERE application_id=%s", (loan["id"],)
    ).fetchone()
    assert record is not None and record[0]["result"]["outcome"] == outcome
    assert record[0]["result"]["facts"]["credit_score"] == score
    assert record[0]["result"]["facts"]["monthly_income"] == income
    public = client.get(path + "/decision").json()["data"]["decision"]
    assert "facts" not in public and "trace" not in public and "fraud_assessment" not in public
    assert client.get(path).json()["data"]["assessment"] == data["assessment"]


@pytest.mark.parametrize("kind", ["CREDIT", "INCOME", "FRAUD"])
def test_required_dependency_failure_has_no_business_decision(
    isolated_auth_target, database_connection, kind
):
    client, path, loan = ready(isolated_auth_target)
    set_provider_scenario(
        database_connection, loan["id"], isolated_auth_target[1], "HTTP_503", kind
    )
    key = uuid4().hex
    reply = write(
        client,
        "POST",
        path + "/submit-assessment",
        {"accepted_demo_terms": True},
        loan["row_version"],
        key,
    )
    assert_status(reply, 503)
    assert reply.json()["data"]["status"] == "PROCESSING_ERROR"
    assert (
        database_connection.execute(
            "SELECT count(*) FROM loan_decisions WHERE application_id=%s", (loan["id"],)
        ).fetchone()[0]
        == 0
    )
    attempts = database_connection.execute(
        "SELECT count(*) FROM decision_provider_attempts a JOIN decision_executions e "
        "ON e.id=a.execution_id WHERE e.application_id=%s AND a.provider_kind=%s",
        (loan["id"], kind),
    ).fetchone()[0]
    assert attempts == 3
    set_provider_scenario(database_connection, loan["id"], isolated_auth_target[1], "SUCCESS", kind)
    old = write(
        client,
        "POST",
        path + "/submit-assessment",
        {"accepted_demo_terms": True},
        loan["row_version"],
        key,
    )
    assert_status(old, 503)
    assert old.json()["data"] == reply.json()["data"]
    assert_status(
        write(
            client,
            "POST",
            f"/api/v1/decisions/{loan['id']}/evaluate",
            {},
            reply.json()["data"]["row_version"],
            uuid4().hex,
        ),
        403,
    )


def test_runtime_cannot_mutate_policy_decision_attempts_or_assignments(runtime_connection):
    for statement in (
        "UPDATE decision_policies SET version=version WHERE false",
        "DELETE FROM decision_policies WHERE false",
        "UPDATE loan_decisions SET outcome=outcome WHERE false",
        "DELETE FROM loan_decisions WHERE false",
        "UPDATE decision_provider_attempts SET code=code WHERE false",
        "DELETE FROM decision_provider_attempts WHERE false",
        "DELETE FROM decision_executions WHERE false",
        "UPDATE decision_assignments SET evaluator_id=evaluator_id WHERE false",
    ):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            runtime_connection.execute(statement)
        runtime_connection.rollback()


def test_live_policy_publication_replay_and_immutable_payload(
    isolated_auth_target, database_connection
):
    client = sign_in(isolated_auth_target)
    email = isolated_auth_target[1]
    assert email.startswith("qa.auth.") and email.endswith("@example.test")
    user = database_connection.execute(
        "SELECT id FROM users WHERE email=%s AND full_name=%s",
        (email, "Independent synthetic authentication fixture"),
    ).fetchone()
    assert user is not None
    database_connection.execute("DELETE FROM user_roles WHERE user_id=%s", (user[0],))
    database_connection.execute(
        "INSERT INTO user_roles(user_id,role_id) SELECT %s,id FROM roles "
        "WHERE code='ADMINISTRATOR'",
        (user[0],),
    )
    database_connection.commit()
    policies = client.get("/api/v1/policies")
    assert_status(policies, 200)
    definition = policies.json()["data"]["items"][0]["definition"]
    definition["version"] += 1
    key = uuid4().hex
    published = write(client, "POST", "/api/v1/policies", {"definition": definition}, key=key)
    assert_status(published, 201)
    repeated = write(client, "POST", "/api/v1/policies", {"definition": definition}, key=key)
    assert repeated.json()["data"] == published.json()["data"]
    assert repeated.headers["Idempotent-Replayed"] == "true"
    assert_status(
        write(client, "POST", "/api/v1/policies", {"definition": definition}, key=uuid4().hex), 409
    )
    with pytest.raises(psycopg.errors.CheckViolation), database_connection.transaction():
        database_connection.execute(
            "UPDATE decision_policies SET checksum=%s WHERE id=%s",
            ("a" * 64, published.json()["data"]["id"]),
        )
