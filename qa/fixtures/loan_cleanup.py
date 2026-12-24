"""Delete only generated test users' loan children after a live target identity check."""

from uuid import UUID

import psycopg


def delete_owned_loans(connection: psycopg.Connection, user_ids: list[UUID]) -> None:
    if not user_ids:
        return
    identity = connection.execute(
        "SELECT current_database(), current_user, host(inet_server_addr()), inet_server_port()"
    ).fetchone()
    if identity != ("loanquality_test", "loanquality_test", "127.0.0.1", 55432):
        raise ValueError("Loan fixture cleanup refused a non-allowlisted target.")
    loan_ids = [
        row[0]
        for row in connection.execute(
            "SELECT l.id FROM loan_applications l JOIN applicants a ON a.id=l.applicant_id "
            "WHERE a.user_id=ANY(%s)",
            (user_ids,),
        ).fetchall()
    ]
    connection.execute(
        "DELETE FROM decision_provider_attempts WHERE execution_id IN "
        "(SELECT id FROM decision_executions WHERE application_id=ANY(%s))",
        (loan_ids,),
    )
    for table in (
        "review_evidence_requests",
        "review_evidence_acceptances",
        "review_evidence_verifications",
        "review_evidence_submissions",
        "review_resolutions",
        "review_events",
        "review_override_grants",
        "review_assignments",
        "loan_decisions",
        "decision_executions",
        "decision_assignments",
    ):
        connection.execute(f"DELETE FROM {table} WHERE application_id=ANY(%s)", (loan_ids,))
    connection.execute(
        "DELETE FROM idempotency_requests WHERE actor_id=ANY(%s) OR resource_id=ANY(%s)",
        (user_ids, loan_ids),
    )
    connection.execute(
        "DELETE FROM audit_logs WHERE target_id IN "
        "(SELECT id FROM kyc_documents WHERE application_id=ANY(%s)) OR target_id IN "
        "(SELECT id FROM kyc_verifications WHERE application_id=ANY(%s))",
        (loan_ids, loan_ids),
    )
    connection.execute(
        "DELETE FROM kyc_provider_attempts WHERE verification_id IN "
        "(SELECT id FROM kyc_verifications WHERE application_id=ANY(%s))",
        (loan_ids,),
    )
    connection.execute("DELETE FROM kyc_verifications WHERE application_id=ANY(%s)", (loan_ids,))
    connection.execute("DELETE FROM synthetic_identity_claims WHERE owner_id=ANY(%s)", (user_ids,))
    connection.execute(
        "DELETE FROM mock_provider_controls WHERE application_id=ANY(%s)", (loan_ids,)
    )
    connection.execute("DELETE FROM kyc_documents WHERE application_id=ANY(%s)", (loan_ids,))
    connection.execute("DELETE FROM kyc_cases WHERE application_id=ANY(%s)", (loan_ids,))
    connection.execute(
        "DELETE FROM application_status_history WHERE application_id=ANY(%s)", (loan_ids,)
    )
    connection.execute("DELETE FROM financial_profiles WHERE application_id=ANY(%s)", (loan_ids,))
    connection.execute(
        "DELETE FROM audit_logs WHERE target_id=ANY(%s) OR target_id IN "
        "(SELECT id FROM applicants WHERE user_id=ANY(%s))",
        (loan_ids, user_ids),
    )
    connection.execute("DELETE FROM loan_applications WHERE id=ANY(%s)", (loan_ids,))
    connection.execute("DELETE FROM applicants WHERE user_id=ANY(%s)", (user_ids,))
    connection.execute(
        "DELETE FROM audit_logs WHERE target_id IN "
        "(SELECT id FROM decision_policies WHERE author_id=ANY(%s))",
        (user_ids,),
    )
    connection.execute("DELETE FROM decision_policies WHERE author_id=ANY(%s)", (user_ids,))
