"""Real two-connection visibility, rollback, savepoint and optimistic-write checks."""

from uuid import uuid4

import psycopg
import pytest
from fixtures.database import guarded_connection
from fixtures.sql import insert_synthetic_user

pytestmark = [pytest.mark.database, pytest.mark.integration]


def test_uncommitted_changes_are_invisible_and_rollback_leaves_no_row(database_connection):
    observer = guarded_connection("TEST_DATABASE_URL", "loanquality_test")
    try:
        identifier = insert_synthetic_user(database_connection)
        assert database_connection.execute(
            "SELECT id FROM users WHERE id=%s", (identifier,)
        ).fetchone()
        assert (
            observer.execute("SELECT id FROM users WHERE id=%s", (identifier,)).fetchone() is None
        )
        database_connection.rollback()
        observer.rollback()
        assert (
            observer.execute("SELECT id FROM users WHERE id=%s", (identifier,)).fetchone() is None
        )
    finally:
        observer.rollback()
        observer.close()


def test_savepoint_failure_preserves_outer_work(database_connection):
    identifier = insert_synthetic_user(database_connection)
    with pytest.raises(psycopg.errors.UniqueViolation), database_connection.transaction():
        database_connection.execute(
            "INSERT INTO user_roles (user_id,role_id) "
            "SELECT %s,id FROM roles WHERE code='APPLICANT'",
            (identifier,),
        )
        database_connection.execute(
            "INSERT INTO user_roles (user_id,role_id) "
            "SELECT %s,id FROM roles WHERE code='APPLICANT'",
            (identifier,),
        )
    assert database_connection.execute("SELECT id FROM users WHERE id=%s", (identifier,)).fetchone()
    assert database_connection.execute(
        "SELECT count(*) FROM user_roles WHERE user_id=%s", (identifier,)
    ).fetchone() == (0,)


def test_committed_profile_has_one_winner_for_the_same_revision():
    writer = guarded_connection("TEST_DATABASE_URL", "loanquality_test")
    contender = guarded_connection("TEST_DATABASE_URL", "loanquality_test")
    user_id = None
    try:
        user_id = insert_synthetic_user(writer)
        profile = uuid4()
        writer.execute(
            "INSERT INTO applicants (id,user_id,synthetic_reference) VALUES (%s,%s,%s)",
            (profile, user_id, "SYN-TRANSACTION-" + profile.hex),
        )
        writer.commit()
        assert contender.execute(
            "SELECT row_version FROM applicants WHERE id=%s", (profile,)
        ).fetchone() == (1,)
        contender.rollback()
        changed = writer.execute(
            "UPDATE applicants SET row_version=row_version+1,employment_months=48 "
            "WHERE id=%s AND row_version=1",
            (profile,),
        ).rowcount
        writer.commit()
        stale = contender.execute(
            "UPDATE applicants SET row_version=row_version+1,employment_months=60 "
            "WHERE id=%s AND row_version=1",
            (profile,),
        ).rowcount
        contender.commit()
        assert (changed, stale) == (1, 0)
        assert writer.execute(
            "SELECT row_version,employment_months FROM applicants WHERE id=%s", (profile,)
        ).fetchone() == (2, 48)
    finally:
        contender.rollback()
        contender.close()
        writer.rollback()
        if user_id is not None:
            writer.execute("DELETE FROM applicants WHERE user_id=%s", (user_id,))
            writer.execute(
                "DELETE FROM users WHERE id=%s AND email=%s",
                (user_id, f"qa.transaction.{user_id.hex}@example.test"),
            )
            writer.commit()
        writer.close()


def test_current_schema_head_and_immutable_decision_guards(database_connection):
    assert database_connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
        "0006_policy_publication_keys",
    )
    triggers = database_connection.execute(
        "SELECT tgname FROM pg_trigger WHERE NOT tgisinternal AND tgname = ANY(%s)",
        (
            [
                "trg_decision_policies_immutable",
                "trg_loan_decisions_immutable",
                "trg_decision_executions_immutable",
            ],
        ),
    ).fetchall()
    assert len(triggers) == 3
