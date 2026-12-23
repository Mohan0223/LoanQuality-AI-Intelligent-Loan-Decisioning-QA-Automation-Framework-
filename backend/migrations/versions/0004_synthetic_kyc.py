"""Private synthetic documents, fenced KYC checks and isolated mock controls.

Revision ID: 0004_synthetic_kyc
Revises: 0003_loan_management
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import postgresql

revision: str = "0004_synthetic_kyc"
down_revision: str | None = "0003_loan_management"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "kyc_cases",
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("row_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("evidence_version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "status",
            sa.String(length=24),
            server_default=sa.text("'NOT_SUBMITTED'"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('NOT_SUBMITTED','PENDING','VERIFIED','FAILED','EXPIRED',"
            "'MANUAL_REVIEW','SERVICE_UNAVAILABLE')",
            name=op.f("ck_kyc_cases_status_allowed"),
        ),
        sa.CheckConstraint("evidence_version >= 0", name=op.f("ck_kyc_cases_evidence_nonnegative")),
        sa.CheckConstraint("row_version >= 1", name=op.f("ck_kyc_cases_revision_positive")),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["loan_applications.id"],
            name=op.f("fk_kyc_cases_application_id_loan_applications"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("application_id", name=op.f("pk_kyc_cases")),
    )
    op.create_table(
        "kyc_documents",
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("document_type", sa.String(length=24), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("synthetic_identity_reference", sa.String(length=50), nullable=False),
        sa.Column("expires_on", sa.Date(), nullable=False),
        sa.Column("format", sa.String(length=4), nullable=False),
        sa.Column("media_type", sa.String(length=32), nullable=False),
        sa.Column("download_name", sa.String(length=64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("encrypted_content", sa.LargeBinary(), nullable=True),
        sa.Column("purged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "document_type IN ('SYNTHETIC_IDENTITY','MOCK_PAN','ADDRESS_PROOF',"
            "'INCOME_PROOF','EMPLOYMENT_PROOF')",
            name=op.f("ck_kyc_documents_type_allowed"),
        ),
        sa.CheckConstraint(
            "format IN ('pdf','png','jpeg')", name=op.f("ck_kyc_documents_format_allowed")
        ),
        sa.CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_kyc_documents_hash_format")),
        sa.CheckConstraint(
            "synthetic_identity_reference ~ '^SYN-ID-[A-Z0-9][A-Z0-9-]{0,42}$'",
            name=op.f("ck_kyc_documents_identity_synthetic"),
        ),
        sa.CheckConstraint(
            "(encrypted_content IS NULL) = (purged_at IS NOT NULL)",
            name=op.f("ck_kyc_documents_purge_consistent"),
        ),
        sa.CheckConstraint(
            "size_bytes BETWEEN 1 AND 10485760", name=op.f("ck_kyc_documents_size_bounds")
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_kyc_documents_version_positive")),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["loan_applications.id"],
            name=op.f("fk_kyc_documents_application_id_loan_applications"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_kyc_documents")),
        sa.UniqueConstraint(
            "application_id", "version", name=op.f("uq_kyc_documents_application_id")
        ),
        sa.UniqueConstraint("download_name", name=op.f("uq_kyc_documents_download_name")),
    )
    op.create_table(
        "kyc_verifications",
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("started_revision", sa.Integer(), nullable=False),
        sa.Column("claim_token", sa.Uuid(), nullable=False),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("evidence_version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("document_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("reason_codes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("provider_reference", sa.String(length=100), nullable=True),
        sa.Column("provider_version", sa.String(length=50), nullable=True),
        sa.Column("correlation_id", sa.String(length=64), nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column(
            "response_json",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("response_version", sa.Integer(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(completed_at IS NULL AND status = 'PENDING' AND http_status IS NULL "
            "AND response_json IS NULL AND response_version IS NULL) OR "
            "(completed_at IS NOT NULL AND status <> 'PENDING' AND http_status IS NOT NULL "
            "AND response_json IS NOT NULL AND response_version IS NOT NULL)",
            name=op.f("ck_kyc_verifications_completion_consistent"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(document_snapshot) = 'array'",
            name=op.f("ck_kyc_verifications_documents_array"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(reason_codes) = 'array'", name=op.f("ck_kyc_verifications_reasons_array")
        ),
        sa.CheckConstraint(
            "request_hash ~ '^[0-9a-f]{64}$'", name=op.f("ck_kyc_verifications_hash_format")
        ),
        sa.CheckConstraint(
            "response_json IS NULL OR jsonb_typeof(response_json) = 'object'",
            name=op.f("ck_kyc_verifications_response_object"),
        ),
        sa.CheckConstraint(
            "status IN ('NOT_SUBMITTED','PENDING','VERIFIED','FAILED','EXPIRED',"
            "'MANUAL_REVIEW','SERVICE_UNAVAILABLE')",
            name=op.f("ck_kyc_verifications_status_allowed"),
        ),
        sa.CheckConstraint(
            "attempt_count BETWEEN 0 AND 3", name=op.f("ck_kyc_verifications_attempts_bounds")
        ),
        sa.CheckConstraint(
            "char_length(idempotency_key) BETWEEN 1 AND 128",
            name=op.f("ck_kyc_verifications_key_bounds"),
        ),
        sa.CheckConstraint(
            "evidence_version >= 0", name=op.f("ck_kyc_verifications_evidence_nonnegative")
        ),
        sa.CheckConstraint(
            "http_status IS NULL OR http_status IN (200,503)",
            name=op.f("ck_kyc_verifications_http_status_allowed"),
        ),
        sa.CheckConstraint(
            "response_version IS NULL OR response_version >= 1",
            name=op.f("ck_kyc_verifications_response_version_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_kyc_verifications_actor_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["loan_applications.id"],
            name=op.f("fk_kyc_verifications_application_id_loan_applications"),
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "started_revision >= 1", name=op.f("ck_kyc_verifications_started_revision_positive")
        ),
        sa.UniqueConstraint(
            "application_id", "started_revision", name=op.f("uq_kyc_verifications_application_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_kyc_verifications")),
        sa.UniqueConstraint(
            "actor_id",
            "application_id",
            "idempotency_key",
            name=op.f("uq_kyc_verifications_actor_id"),
        ),
    )
    op.create_table(
        "kyc_provider_attempts",
        sa.Column("verification_id", sa.Uuid(), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("outcome", sa.String(length=24), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("correlation_id", sa.String(length=64), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "attempt_number BETWEEN 1 AND 3", name=op.f("ck_kyc_provider_attempts_number_bounds")
        ),
        sa.CheckConstraint(
            "duration_ms >= 0", name=op.f("ck_kyc_provider_attempts_duration_nonnegative")
        ),
        sa.CheckConstraint(
            "http_status IS NULL OR http_status BETWEEN 100 AND 599",
            name=op.f("ck_kyc_provider_attempts_http_status_bounds"),
        ),
        sa.ForeignKeyConstraint(
            ["verification_id"],
            ["kyc_verifications.id"],
            name=op.f("fk_kyc_provider_attempts_verification_id_kyc_verifications"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_kyc_provider_attempts")),
        sa.UniqueConstraint(
            "verification_id",
            "attempt_number",
            name=op.f("uq_kyc_provider_attempts_verification_id"),
        ),
    )
    op.create_table(
        "synthetic_identity_claims",
        sa.Column("identity_reference", sa.String(length=50), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("first_application_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "identity_reference ~ '^SYN-ID-[A-Z0-9][A-Z0-9-]{0,42}$'",
            name=op.f("ck_synthetic_identity_claims_identity_synthetic"),
        ),
        sa.ForeignKeyConstraint(
            ["first_application_id"],
            ["loan_applications.id"],
            name=op.f("fk_synthetic_identity_claims_first_application_id_loan_applications"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
            name=op.f("fk_synthetic_identity_claims_owner_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("identity_reference", name=op.f("pk_synthetic_identity_claims")),
    )
    op.create_table(
        "mock_provider_controls",
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("provider_kind", sa.String(length=16), nullable=False),
        sa.Column("scenario", sa.String(length=50), nullable=False),
        sa.Column(
            "facts", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True
        ),
        sa.CheckConstraint(
            "facts IS NULL OR jsonb_typeof(facts) = 'object'",
            name=op.f("ck_mock_provider_controls_facts_object"),
        ),
        sa.CheckConstraint(
            "provider_kind IN ('IDENTITY','CREDIT','INCOME','FRAUD','NOTIFICATION')",
            name=op.f("ck_mock_provider_controls_kind_allowed"),
        ),
        sa.CheckConstraint(
            "char_length(scenario) BETWEEN 1 AND 50",
            name=op.f("ck_mock_provider_controls_scenario_nonblank"),
        ),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["loan_applications.id"],
            name=op.f("fk_mock_provider_controls_application_id_loan_applications"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "application_id", "provider_kind", name=op.f("pk_mock_provider_controls")
        ),
    )

    op.create_index(
        "ix_kyc_documents_application_type_version",
        "kyc_documents",
        ["application_id", "document_type", "version"],
    )
    op.create_index(
        "ix_kyc_verifications_application_created",
        "kyc_verifications",
        ["application_id", "created_at", "id"],
    )
    op.create_index(
        "ix_kyc_verifications_application_evidence",
        "kyc_verifications",
        ["application_id", "evidence_version"],
    )
    op.execute("""
        CREATE FUNCTION protect_completed_kyc_verification() RETURNS trigger
        LANGUAGE plpgsql AS $$ BEGIN
            IF OLD.completed_at IS NOT NULL AND NEW IS DISTINCT FROM OLD THEN
                RAISE EXCEPTION 'Completed KYC verification is immutable' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END $$;
        CREATE TRIGGER trg_kyc_verifications_immutable
            BEFORE UPDATE ON kyc_verifications
            FOR EACH ROW EXECUTE FUNCTION protect_completed_kyc_verification();
    """)
    op.execute("""
        DO $$ DECLARE runtime_role name; BEGIN
            runtime_role := CASE current_database()
                WHEN 'loanquality_dev' THEN 'loanquality_app'
                WHEN 'loanquality_test' THEN 'loanquality_test_runtime'
                ELSE NULL END;
            IF runtime_role IS NULL THEN RAISE EXCEPTION 'Unexpected migration target'; END IF;
            EXECUTE format('GRANT SELECT, INSERT, UPDATE ON TABLE public.kyc_cases,'
                || ' public.kyc_verifications TO %I', runtime_role);
            EXECUTE format('GRANT SELECT, INSERT ON TABLE public.kyc_documents,'
                || ' public.kyc_provider_attempts, public.synthetic_identity_claims TO %I',
                runtime_role);
            IF current_database() = 'loanquality_test' THEN
                EXECUTE format('GRANT SELECT ON TABLE public.mock_provider_controls TO %I',
                    runtime_role);
            END IF;
        END $$;
    """)


def downgrade() -> None:
    arguments = context.get_x_argument(as_dictionary=True)
    if arguments.get("environment") != "test" or arguments.get("allow_test_reset") != "true":
        raise ValueError("Removing KYC data requires test and -x allow_test_reset=true.")
    op.execute("""
        DO $$ BEGIN
            IF current_database() <> 'loanquality_test' THEN
                RAISE EXCEPTION 'Schema rollback is restricted to the isolated test database';
            END IF;
        END $$;
    """)
    op.execute("DROP TRIGGER trg_kyc_verifications_immutable ON kyc_verifications")
    op.execute("DROP FUNCTION protect_completed_kyc_verification()")
    op.drop_table("mock_provider_controls")
    op.drop_table("synthetic_identity_claims")
    op.drop_table("kyc_provider_attempts")
    op.drop_table("kyc_verifications")
    op.drop_table("kyc_documents")
    op.drop_table("kyc_cases")
