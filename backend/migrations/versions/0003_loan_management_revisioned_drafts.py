"""Revisioned applicant profiles, declared evidence and durable loan idempotency.

Revision ID: 0003_loan_management
Revises: 0002_authentication
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import postgresql

revision: str = "0003_loan_management"
down_revision: str | None = "0002_authentication"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "applicants",
        sa.Column("row_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_applicants_row_version_positive"), "applicants", "row_version >= 1"
    )
    op.add_column("loan_applications", sa.Column("synthetic_kyc_reference", sa.String(100)))
    op.add_column("application_status_history", sa.Column("reason_text", sa.String(255)))
    op.create_table(
        "idempotency_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("request_scope", sa.String(100), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("response_json", postgresql.JSONB(), nullable=False),
        sa.Column("response_version", sa.Integer(), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_idempotency_requests")),
        sa.UniqueConstraint(
            "actor_id",
            "request_scope",
            "idempotency_key",
            name=op.f("uq_idempotency_requests_actor_id"),
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            ondelete="RESTRICT",
            name=op.f("fk_idempotency_requests_actor_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["resource_id"],
            ["loan_applications.id"],
            ondelete="RESTRICT",
            name=op.f("fk_idempotency_requests_resource_id_loan_applications"),
        ),
        sa.CheckConstraint(
            "char_length(btrim(request_scope)) > 0",
            name=op.f("ck_idempotency_requests_scope_nonblank"),
        ),
        sa.CheckConstraint(
            "char_length(btrim(idempotency_key)) > 0",
            name=op.f("ck_idempotency_requests_key_nonblank"),
        ),
        sa.CheckConstraint(
            "request_hash ~ '^[0-9a-f]{64}$'", name=op.f("ck_idempotency_requests_hash_format")
        ),
        sa.CheckConstraint(
            "jsonb_typeof(response_json) = 'object'",
            name=op.f("ck_idempotency_requests_response_object"),
        ),
        sa.CheckConstraint(
            "response_version >= 1", name=op.f("ck_idempotency_requests_version_positive")
        ),
        sa.CheckConstraint(
            "http_status IN (200, 201)", name=op.f("ck_idempotency_requests_status_allowed")
        ),
    )
    op.create_index("ix_idempotency_requests_resource", "idempotency_requests", ["resource_id"])
    op.execute("""
        DO $$ DECLARE runtime_role name; BEGIN
            runtime_role := CASE current_database()
                WHEN 'loanquality_dev' THEN 'loanquality_app'
                WHEN 'loanquality_test' THEN 'loanquality_test_runtime'
                ELSE NULL END;
            IF runtime_role IS NULL THEN RAISE EXCEPTION 'Unexpected migration target'; END IF;
            EXECUTE format('GRANT SELECT, INSERT ON TABLE public.idempotency_requests TO %I',
                           runtime_role);
        END $$;
    """)


def downgrade() -> None:
    arguments = context.get_x_argument(as_dictionary=True)
    if arguments.get("environment") != "test" or arguments.get("allow_test_reset") != "true":
        raise ValueError("Removing loan metadata requires test and -x allow_test_reset=true.")
    op.execute("""
        DO $$ BEGIN
            IF current_database() <> 'loanquality_test' THEN
                RAISE EXCEPTION 'Schema rollback is restricted to the isolated test database';
            END IF;
        END $$;
    """)
    op.drop_index("ix_idempotency_requests_resource", table_name="idempotency_requests")
    op.drop_table("idempotency_requests")
    op.drop_column("application_status_history", "reason_text")
    op.drop_column("loan_applications", "synthetic_kyc_reference")
    op.drop_constraint(op.f("ck_applicants_row_version_positive"), "applicants", type_="check")
    op.drop_column("applicants", "row_version")
