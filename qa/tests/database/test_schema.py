"""Initial PostgreSQL invariants tested through SQL, without backend imports.

All rows created by these tests belong to a function-scoped transaction. Tests
never truncate tables or update seeded catalog rows. Synthetic disabled users
have opaque unusable digests, not functional login credentials.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.types.json import Jsonb

pytestmark = pytest.mark.database


def insert_user(connection: psycopg.Connection, email: str | None = None) -> UUID:
    identifier = uuid4()
    connection.execute(
        "INSERT INTO users (id, email, full_name, password_hash) VALUES (%s, %s, %s, %s)",
        (
            identifier,
            email or f"schema.{identifier.hex}@example.test",
            "Synthetic database fixture",
            sha256(uuid4().bytes).hexdigest(),
        ),
    )
    return identifier


def insert_application(connection: psycopg.Connection) -> UUID:
    user_id = insert_user(connection)
    applicant_id = uuid4()
    application_id = uuid4()
    connection.execute(
        "INSERT INTO applicants (id, user_id, synthetic_reference) VALUES (%s, %s, %s)",
        (applicant_id, user_id, f"SYNTHETIC-{applicant_id.hex}"),
    )
    connection.execute(
        "INSERT INTO loan_applications (id, applicant_id, application_number) VALUES (%s, %s, %s)",
        (application_id, applicant_id, f"QA-{application_id.hex}"),
    )
    return application_id


def insert_product(
    connection: psycopg.Connection,
    *,
    code: str | None = None,
    version: int = 1,
    status: str = "DRAFT",
    minimum_amount: Decimal = Decimal("10000.00"),
    maximum_amount: Decimal = Decimal("500000.00"),
    effective_from: datetime | None = None,
    effective_to: datetime | None = None,
) -> UUID:
    identifier = uuid4()
    connection.execute(
        """
        INSERT INTO loan_products (
            id, code, version, name, description, status, minimum_amount, maximum_amount,
            minimum_tenure_months, maximum_tenure_months, annual_interest_rate,
            minimum_credit_score, required_document_types, effective_from, effective_to
        ) VALUES (%s, %s, %s, %s, 'Synthetic phase 2 fixture', %s, %s, %s, 6, 60, %s, 600, %s, %s, %s)
        """,
        (
            identifier,
            code or f"QA-{identifier.hex}",
            version,
            "Synthetic schema fixture",
            status,
            minimum_amount,
            maximum_amount,
            Decimal("12.0000"),
            Jsonb(["SYNTHETIC_IDENTITY"]),
            effective_from or datetime(2030, 1, 1, tzinfo=UTC),
            effective_to,
        ),
    )
    return identifier


def test_seed_catalog_has_five_roles_and_published_products(database_connection):
    roles = {row[0] for row in database_connection.execute("SELECT code FROM roles")}
    assert roles == {
        "APPLICANT",
        "LOAN_OFFICER",
        "RISK_ANALYST",
        "ADMINISTRATOR",
        "QA_ENGINEER",
    }
    products = database_connection.execute(
        "SELECT code, version FROM loan_products WHERE status = 'PUBLISHED'"
    ).fetchall()
    assert {code for code, _ in products} == {
        "PERSONAL",
        "EDUCATION",
        "BUSINESS",
        "VEHICLE",
        "HOME",
    }
    assert len(products) == 5
    assert all(version == 1 for _, version in products)


def test_seeded_qa_and_base_roles_do_not_gain_implicit_admin_or_override(
    database_connection,
):
    assert database_connection.execute(
        "SELECT 1 FROM permissions WHERE code = 'decision:override'"
    ).fetchone() == (1,)
    qa_permissions = {
        row[0]
        for row in database_connection.execute(
            """
            SELECT p.code FROM permissions p
            JOIN role_permissions rp ON rp.permission_id = p.id
            JOIN roles r ON r.id = rp.role_id
            WHERE r.code = 'QA_ENGINEER'
            """
        )
    }
    assert qa_permissions
    assert not qa_permissions.intersection(
        {
            "user:manage",
            "role:manage",
            "product:manage",
            "policy:manage",
            "decision:override",
        }
    )
    assert database_connection.execute(
        """
        SELECT count(*) FROM role_permissions rp
        JOIN permissions p ON p.id = rp.permission_id
        WHERE p.code = 'decision:override'
        """
    ).fetchone() == (0,)


def test_normalized_email_cannot_be_duplicated(database_connection):
    email = f"duplicate.{uuid4().hex}@example.test"
    insert_user(database_connection, email)
    with pytest.raises(psycopg.errors.UniqueViolation):
        insert_user(database_connection, email)


@pytest.mark.parametrize("email", ["UpperCase@example.test", " trailing@example.test "])
def test_email_must_be_normalized_at_storage_boundary(database_connection, email):
    with pytest.raises(psycopg.errors.CheckViolation):
        insert_user(database_connection, email)


def test_applicant_cannot_reference_an_unknown_user(database_connection):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        database_connection.execute(
            "INSERT INTO applicants (id, user_id, synthetic_reference) VALUES (%s, %s, %s)",
            (uuid4(), uuid4(), f"SYNTHETIC-{uuid4().hex}"),
        )


@pytest.mark.parametrize(
    "field", ["monthly_income", "existing_monthly_debt", "monthly_expenses"]
)
def test_financial_amounts_preserve_decimal_values_and_reject_negatives(
    database_connection, field
):
    application_id = insert_application(database_connection)
    profile_id = uuid4()
    amount = Decimal("10000.25")
    database_connection.execute(
        """
        INSERT INTO financial_profiles (
            id, application_id, monthly_income, existing_monthly_debt, monthly_expenses
        ) VALUES (%s, %s, %s, %s, %s)
        """,
        (profile_id, application_id, amount, amount, amount),
    )
    statement = sql.SQL("SELECT {} FROM financial_profiles WHERE id = %s").format(
        sql.Identifier(field)
    )
    assert database_connection.execute(statement, (profile_id,)).fetchone() == (amount,)
    statement = sql.SQL("UPDATE financial_profiles SET {} = %s WHERE id = %s").format(
        sql.Identifier(field)
    )
    with pytest.raises(psycopg.errors.CheckViolation):
        database_connection.execute(statement, (Decimal("-0.01"), profile_id))


def test_application_has_only_one_financial_profile(database_connection):
    application_id = insert_application(database_connection)
    database_connection.execute(
        "INSERT INTO financial_profiles (id, application_id) VALUES (%s, %s)",
        (uuid4(), application_id),
    )
    with pytest.raises(psycopg.errors.UniqueViolation):
        database_connection.execute(
            "INSERT INTO financial_profiles (id, application_id) VALUES (%s, %s)",
            (uuid4(), application_id),
        )


def test_submission_state_cannot_omit_frozen_submission_facts(database_connection):
    application_id = insert_application(database_connection)
    with pytest.raises(psycopg.errors.CheckViolation):
        database_connection.execute(
            "UPDATE loan_applications SET status = 'SUBMITTED' WHERE id = %s",
            (application_id,),
        )


def test_account_token_digest_cannot_be_reused(database_connection):
    user_id = insert_user(database_connection)
    digest = sha256(uuid4().bytes).hexdigest()
    created = datetime.now(UTC)
    parameters = (user_id, digest, created, created + timedelta(minutes=15))
    statement = """
        INSERT INTO account_tokens (id, user_id, token_purpose, token_hash, created_at, expires_at)
        VALUES (%s, %s, 'VERIFY_EMAIL', %s, %s, %s)
    """
    database_connection.execute(statement, (uuid4(), *parameters))
    with pytest.raises(psycopg.errors.UniqueViolation):
        database_connection.execute(statement, (uuid4(), *parameters))


def test_account_token_expiry_must_follow_creation(database_connection):
    user_id = insert_user(database_connection)
    created = datetime.now(UTC)
    with pytest.raises(psycopg.errors.CheckViolation):
        database_connection.execute(
            """
            INSERT INTO account_tokens (
                id, user_id, token_purpose, token_hash, created_at, expires_at
            ) VALUES (%s, %s, 'RESET_PASSWORD', %s, %s, %s)
            """,
            (uuid4(), user_id, sha256(uuid4().bytes).hexdigest(), created, created),
        )


def test_refresh_token_requires_a_real_session_family(database_connection):
    created = datetime.now(UTC)
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        database_connection.execute(
            """
            INSERT INTO refresh_tokens (id, token_family_id, token_hash, created_at, expires_at)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (
                uuid4(),
                uuid4(),
                sha256(uuid4().bytes).hexdigest(),
                created,
                created + timedelta(days=1),
            ),
        )


def test_product_rejects_reversed_amount_bounds(database_connection):
    with pytest.raises(psycopg.errors.CheckViolation):
        insert_product(
            database_connection,
            minimum_amount=Decimal("20000.00"),
            maximum_amount=Decimal("10000.00"),
        )


def test_published_product_versions_cannot_have_overlapping_effective_periods(
    database_connection,
):
    code = f"QA-{uuid4().hex}"
    insert_product(
        database_connection,
        code=code,
        status="PUBLISHED",
        effective_from=datetime(2030, 1, 1, tzinfo=UTC),
        effective_to=datetime(2031, 1, 1, tzinfo=UTC),
    )
    with pytest.raises(psycopg.errors.ExclusionViolation):
        insert_product(
            database_connection,
            code=code,
            version=2,
            status="PUBLISHED",
            effective_from=datetime(2030, 6, 1, tzinfo=UTC),
            effective_to=datetime(2032, 1, 1, tzinfo=UTC),
        )


def test_published_product_financial_configuration_cannot_be_rewritten(
    database_connection,
):
    product_id = insert_product(database_connection, status="PUBLISHED")
    with pytest.raises(psycopg.errors.CheckViolation):
        database_connection.execute(
            "UPDATE loan_products SET annual_interest_rate = %s WHERE id = %s",
            (Decimal("99.0000"), product_id),
        )


def test_runtime_role_can_append_and_read_an_audit_event(runtime_connection):
    identifier = uuid4()
    runtime_connection.execute(
        """
        INSERT INTO audit_logs (id, event_name, target_type, request_id, details)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (
            identifier,
            "qa.schema_check",
            "synthetic_fixture",
            uuid4().hex,
            Jsonb({"synthetic": True}),
        ),
    )
    assert runtime_connection.execute(
        "SELECT event_name, details FROM audit_logs WHERE id = %s", (identifier,)
    ).fetchone() == ("qa.schema_check", {"synthetic": True})


@pytest.mark.parametrize("operation", ["UPDATE", "DELETE"])
def test_runtime_role_cannot_mutate_existing_audit_history(
    runtime_connection, operation
):
    statement = (
        "UPDATE audit_logs SET event_name = 'qa.forbidden' WHERE id = %s"
        if operation == "UPDATE"
        else "DELETE FROM audit_logs WHERE id = %s"
    )
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        runtime_connection.execute(statement, (uuid4(),))


def test_runtime_role_cannot_create_tables(runtime_connection):
    statement = sql.SQL("CREATE TABLE public.{} (id integer)").format(
        sql.Identifier(f"qa_forbidden_{uuid4().hex}")
    )
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        runtime_connection.execute(statement)


@pytest.mark.parametrize(
    "field", ["monthly_income", "existing_monthly_debt", "monthly_expenses"]
)
def test_financial_amounts_reject_nan(database_connection, field):
    application_id = insert_application(database_connection)
    statement = sql.SQL(
        "INSERT INTO financial_profiles (id, application_id, {}) VALUES (%s, %s, %s)"
    ).format(sql.Identifier(field))
    with pytest.raises(psycopg.errors.CheckViolation):
        database_connection.execute(
            statement, (uuid4(), application_id, Decimal("NaN"))
        )


def test_adjacent_published_product_periods_are_valid(database_connection):
    code = f"QA-{uuid4().hex}"
    insert_product(
        database_connection,
        code=code,
        status="PUBLISHED",
        effective_from=datetime(2030, 1, 1, tzinfo=UTC),
        effective_to=datetime(2031, 1, 1, tzinfo=UTC),
    )
    insert_product(
        database_connection,
        code=code,
        version=2,
        status="PUBLISHED",
        effective_from=datetime(2031, 1, 1, tzinfo=UTC),
    )
    assert database_connection.execute(
        "SELECT count(*) FROM loan_products WHERE code=%s", (code,)
    ).fetchone() == (2,)


def test_published_product_cannot_be_deleted(database_connection):
    product_id = insert_product(database_connection, status="PUBLISHED")
    with pytest.raises(psycopg.errors.CheckViolation):
        database_connection.execute(
            "DELETE FROM loan_products WHERE id=%s", (product_id,)
        )
