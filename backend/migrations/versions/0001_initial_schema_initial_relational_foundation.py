"""initial relational foundation

Revision ID: 0001_initial_schema
Revises:
"""

# ruff: noqa: E501 -- preserve reviewed generated SQL constraint literals.

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Reviewed schema snapshot: never import live model metadata into a revision.
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.create_table(
        "loan_products",
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "status", sa.String(length=20), server_default=sa.text("'DRAFT'"), nullable=False
        ),
        sa.Column("minimum_amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("maximum_amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("minimum_tenure_months", sa.Integer(), nullable=False),
        sa.Column("maximum_tenure_months", sa.Integer(), nullable=False),
        sa.Column("annual_interest_rate", sa.Numeric(precision=8, scale=4), nullable=False),
        sa.Column("minimum_credit_score", sa.Integer(), nullable=False),
        sa.Column(
            "required_document_types",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "effective_from",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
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
        postgresql.ExcludeConstraint(
            (sa.column("code"), "="),
            (sa.text("tstzrange(effective_from, effective_to, '[)')"), "&&"),
            where=sa.text("status IN ('PUBLISHED', 'ARCHIVED')"),
            using="gist",
            name="ex_loan_products_published_period",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(required_document_types) = 'array'",
            name=op.f("ck_loan_products_documents_array"),
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'PUBLISHED', 'ARCHIVED')",
            name=op.f("ck_loan_products_status_allowed"),
        ),
        sa.CheckConstraint(
            "annual_interest_rate BETWEEN 0 AND 100",
            name=op.f("ck_loan_products_interest_rate_bounds"),
        ),
        sa.CheckConstraint(
            "char_length(btrim(code)) > 0", name=op.f("ck_loan_products_code_nonblank")
        ),
        sa.CheckConstraint(
            "char_length(btrim(description)) > 0",
            name=op.f("ck_loan_products_description_nonblank"),
        ),
        sa.CheckConstraint(
            "char_length(btrim(name)) > 0", name=op.f("ck_loan_products_name_nonblank")
        ),
        sa.CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from",
            name=op.f("ck_loan_products_effective_interval"),
        ),
        sa.CheckConstraint(
            "status <> 'ARCHIVED' OR effective_to IS NOT NULL",
            name=op.f("ck_loan_products_archive_closed"),
        ),
        sa.CheckConstraint(
            "minimum_amount >= 10000 AND maximum_amount <= 5000000 AND minimum_amount <= maximum_amount",
            name=op.f("ck_loan_products_amount_bounds"),
        ),
        sa.CheckConstraint(
            "minimum_credit_score BETWEEN 300 AND 900",
            name=op.f("ck_loan_products_credit_score_bounds"),
        ),
        sa.CheckConstraint(
            "minimum_tenure_months >= 6 AND maximum_tenure_months <= 360 AND minimum_tenure_months <= maximum_tenure_months",
            name=op.f("ck_loan_products_tenure_bounds"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_loan_products_version_positive")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_loan_products")),
        sa.UniqueConstraint("code", "version", name=op.f("uq_loan_products_code")),
    )
    op.create_index(
        "ix_loan_products_status_effective",
        "loan_products",
        ["status", "effective_from"],
        unique=False,
    )
    op.create_table(
        "permissions",
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "char_length(btrim(code)) > 0", name=op.f("ck_permissions_code_nonblank")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_permissions")),
        sa.UniqueConstraint("code", name=op.f("uq_permissions_code")),
    )
    op.create_table(
        "roles",
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "code IN ('APPLICANT', 'LOAN_OFFICER', 'RISK_ANALYST', 'ADMINISTRATOR', 'QA_ENGINEER')",
            name=op.f("ck_roles_code_allowed"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roles")),
        sa.UniqueConstraint("code", name=op.f("uq_roles_code")),
    )
    op.create_table(
        "users",
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("email_verified", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("security_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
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
            "email = lower(btrim(email)) AND char_length(email) > 0 AND email !~ '[[:space:]]'",
            name=op.f("ck_users_email_normalized"),
        ),
        sa.CheckConstraint(
            "char_length(btrim(full_name)) > 0", name=op.f("ck_users_full_name_nonblank")
        ),
        sa.CheckConstraint(
            "char_length(btrim(password_hash)) > 0", name=op.f("ck_users_password_hash_nonblank")
        ),
        sa.CheckConstraint(
            "security_version >= 1", name=op.f("ck_users_security_version_positive")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_table(
        "account_tokens",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_purpose", sa.String(length=32), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "token_hash ~ '^[0-9a-f]{64}$'", name=op.f("ck_account_tokens_token_hash_format")
        ),
        sa.CheckConstraint(
            "token_purpose IN ('VERIFY_EMAIL', 'RESET_PASSWORD')",
            name=op.f("ck_account_tokens_token_purpose_allowed"),
        ),
        sa.CheckConstraint(
            "expires_at > created_at", name=op.f("ck_account_tokens_expiry_after_creation")
        ),
        sa.CheckConstraint(
            "used_at IS NULL OR used_at >= created_at", name=op.f("ck_account_tokens_usage_time")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_account_tokens_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_account_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_account_tokens_token_hash")),
    )
    op.create_index(
        "ix_account_tokens_user_purpose",
        "account_tokens",
        ["user_id", "token_purpose"],
        unique=False,
    )
    op.create_table(
        "applicants",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("synthetic_reference", sa.String(length=100), nullable=False),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("employment_type", sa.String(length=20), nullable=True),
        sa.Column("employment_months", sa.Integer(), nullable=True),
        sa.Column("synthetic_phone", sa.String(length=20), nullable=True),
        sa.Column("synthetic_address_reference", sa.String(length=100), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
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
            "employment_type IS NULL OR employment_type IN ('SALARIED', 'SELF_EMPLOYED', 'STUDENT', 'UNEMPLOYED', 'RETIRED')",
            name=op.f("ck_applicants_employment_type_allowed"),
        ),
        sa.CheckConstraint(
            "char_length(btrim(synthetic_reference)) > 0",
            name=op.f("ck_applicants_reference_nonblank"),
        ),
        sa.CheckConstraint(
            "employment_months IS NULL OR employment_months >= 0",
            name=op.f("ck_applicants_employment_months_nonnegative"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_applicants_user_id_users"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_applicants")),
        sa.UniqueConstraint("synthetic_reference", name=op.f("uq_applicants_synthetic_reference")),
        sa.UniqueConstraint("user_id", name=op.f("uq_applicants_user_id")),
    )
    op.create_table(
        "audit_logs",
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("event_name", sa.String(length=100), nullable=False),
        sa.Column("target_type", sa.String(length=100), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "jsonb_typeof(details) = 'object'", name=op.f("ck_audit_logs_details_object")
        ),
        sa.CheckConstraint(
            "char_length(btrim(event_name)) > 0", name=op.f("ck_audit_logs_event_nonblank")
        ),
        sa.CheckConstraint(
            "char_length(btrim(request_id)) > 0", name=op.f("ck_audit_logs_request_nonblank")
        ),
        sa.CheckConstraint(
            "char_length(btrim(target_type)) > 0", name=op.f("ck_audit_logs_target_type_nonblank")
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_audit_logs_actor_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_index("ix_audit_logs_request", "audit_logs", ["request_id"], unique=False)
    op.create_index(
        "ix_audit_logs_target", "audit_logs", ["target_type", "target_id"], unique=False
    )
    op.create_index("ix_audit_logs_timeline", "audit_logs", ["created_at", "id"], unique=False)
    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("permission_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["permission_id"],
            ["permissions.id"],
            name=op.f("fk_role_permissions_permission_id_permissions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
            name=op.f("fk_role_permissions_role_id_roles"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("role_id", "permission_id", name=op.f("pk_role_permissions")),
    )
    op.create_index(
        op.f("ix_role_permissions_permission_id"),
        "role_permissions",
        ["permission_id"],
        unique=False,
    )
    op.create_table(
        "session_families",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("issued_security_version", sa.Integer(), nullable=False),
        sa.Column("csrf_token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "csrf_token_hash ~ '^[0-9a-f]{64}$'", name=op.f("ck_session_families_csrf_hash_format")
        ),
        sa.CheckConstraint(
            "expires_at > created_at", name=op.f("ck_session_families_expiry_after_creation")
        ),
        sa.CheckConstraint(
            "issued_security_version >= 1",
            name=op.f("ck_session_families_security_version_positive"),
        ),
        sa.CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= created_at",
            name=op.f("ck_session_families_revocation_time"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_session_families_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_session_families")),
    )
    op.create_index("ix_session_families_expiry", "session_families", ["expires_at"], unique=False)
    op.create_index(
        "ix_session_families_user_revoked",
        "session_families",
        ["user_id", "revoked_at"],
        unique=False,
    )
    op.create_table(
        "user_roles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column(
            "assigned_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("assigned_by", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["assigned_by"],
            ["users.id"],
            name=op.f("fk_user_roles_assigned_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"], ["roles.id"], name=op.f("fk_user_roles_role_id_roles"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_user_roles_user_id_users"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("user_id", "role_id", name=op.f("pk_user_roles")),
    )
    op.create_index(op.f("ix_user_roles_role_id"), "user_roles", ["role_id"], unique=False)
    op.create_table(
        "loan_applications",
        sa.Column("applicant_id", sa.Uuid(), nullable=False),
        sa.Column("loan_product_id", sa.Uuid(), nullable=True),
        sa.Column("application_number", sa.String(length=50), nullable=False),
        sa.Column(
            "status", sa.String(length=30), server_default=sa.text("'DRAFT'"), nullable=False
        ),
        sa.Column("row_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("requested_amount", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("tenure_months", sa.Integer(), nullable=True),
        sa.Column("purpose", sa.String(length=255), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_terms_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "submission_snapshot",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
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
            "status IN ('DRAFT', 'SUBMITTED', 'VALIDATING', 'KYC_PENDING', 'RISK_ASSESSMENT', 'FRAUD_CHECK', 'DECISION_PENDING', 'MANUAL_REVIEW', 'APPROVED', 'REJECTED', 'WITHDRAWN', 'PROCESSING_ERROR')",
            name=op.f("ck_loan_applications_status_allowed"),
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'WITHDRAWN') OR (submitted_at IS NOT NULL AND accepted_terms_at IS NOT NULL AND loan_product_id IS NOT NULL AND requested_amount IS NOT NULL AND tenure_months IS NOT NULL AND submission_snapshot IS NOT NULL)",
            name=op.f("ck_loan_applications_submission_complete"),
        ),
        sa.CheckConstraint(
            "submission_snapshot IS NULL OR jsonb_typeof(submission_snapshot) = 'object'",
            name=op.f("ck_loan_applications_snapshot_object"),
        ),
        sa.CheckConstraint(
            "char_length(btrim(application_number)) > 0",
            name=op.f("ck_loan_applications_number_nonblank"),
        ),
        sa.CheckConstraint(
            "requested_amount IS NULL OR requested_amount BETWEEN 10000 AND 5000000",
            name=op.f("ck_loan_applications_amount_bounds"),
        ),
        sa.CheckConstraint(
            "row_version >= 1", name=op.f("ck_loan_applications_row_version_positive")
        ),
        sa.CheckConstraint(
            "tenure_months IS NULL OR tenure_months BETWEEN 6 AND 360",
            name=op.f("ck_loan_applications_tenure_bounds"),
        ),
        sa.ForeignKeyConstraint(
            ["applicant_id"],
            ["applicants.id"],
            name=op.f("fk_loan_applications_applicant_id_applicants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["loan_product_id"],
            ["loan_products.id"],
            name=op.f("fk_loan_applications_loan_product_id_loan_products"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_loan_applications")),
        sa.UniqueConstraint(
            "application_number", name=op.f("uq_loan_applications_application_number")
        ),
    )
    op.create_index(
        op.f("ix_loan_applications_loan_product_id"),
        "loan_applications",
        ["loan_product_id"],
        unique=False,
    )
    op.create_index(
        "ix_loan_applications_owner_created",
        "loan_applications",
        ["applicant_id", "created_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_loan_applications_status_created",
        "loan_applications",
        ["status", "created_at", "id"],
        unique=False,
    )
    op.create_table(
        "refresh_tokens",
        sa.Column("token_family_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "token_hash ~ '^[0-9a-f]{64}$'", name=op.f("ck_refresh_tokens_token_hash_format")
        ),
        sa.CheckConstraint(
            "consumed_at IS NULL OR consumed_at >= created_at",
            name=op.f("ck_refresh_tokens_consumption_time"),
        ),
        sa.CheckConstraint(
            "expires_at > created_at", name=op.f("ck_refresh_tokens_expiry_after_creation")
        ),
        sa.CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= created_at",
            name=op.f("ck_refresh_tokens_revocation_time"),
        ),
        sa.ForeignKeyConstraint(
            ["token_family_id"],
            ["session_families.id"],
            name=op.f("fk_refresh_tokens_token_family_id_session_families"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_refresh_tokens_token_hash")),
    )
    op.create_index(
        op.f("ix_refresh_tokens_token_family_id"),
        "refresh_tokens",
        ["token_family_id"],
        unique=False,
    )
    op.create_table(
        "application_status_history",
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("from_status", sa.String(length=30), nullable=True),
        sa.Column("to_status", sa.String(length=30), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("reason_code", sa.String(length=100), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "from_status IS NULL OR from_status IN ('DRAFT', 'SUBMITTED', 'VALIDATING', 'KYC_PENDING', 'RISK_ASSESSMENT', 'FRAUD_CHECK', 'DECISION_PENDING', 'MANUAL_REVIEW', 'APPROVED', 'REJECTED', 'WITHDRAWN', 'PROCESSING_ERROR')",
            name=op.f("ck_application_status_history_from_status_allowed"),
        ),
        sa.CheckConstraint(
            "to_status IN ('DRAFT', 'SUBMITTED', 'VALIDATING', 'KYC_PENDING', 'RISK_ASSESSMENT', 'FRAUD_CHECK', 'DECISION_PENDING', 'MANUAL_REVIEW', 'APPROVED', 'REJECTED', 'WITHDRAWN', 'PROCESSING_ERROR')",
            name=op.f("ck_application_status_history_to_status_allowed"),
        ),
        sa.CheckConstraint(
            "char_length(btrim(reason_code)) > 0",
            name=op.f("ck_application_status_history_reason_nonblank"),
        ),
        sa.CheckConstraint(
            "char_length(btrim(request_id)) > 0",
            name=op.f("ck_application_status_history_request_nonblank"),
        ),
        sa.CheckConstraint(
            "from_status IS NULL OR from_status <> to_status",
            name=op.f("ck_application_status_history_state_changes"),
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_application_status_history_actor_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["loan_applications.id"],
            name=op.f("fk_application_status_history_application_id_loan_applications"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_application_status_history")),
    )
    op.create_index(
        "ix_application_history_timeline",
        "application_status_history",
        ["application_id", "occurred_at", "id"],
        unique=False,
    )
    op.create_table(
        "financial_profiles",
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("monthly_income", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("existing_monthly_debt", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("monthly_expenses", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("declared_credit_score", sa.Integer(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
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
            "declared_credit_score IS NULL OR declared_credit_score BETWEEN 300 AND 900",
            name=op.f("ck_financial_profiles_declared_score_bounds"),
        ),
        sa.CheckConstraint(
            "existing_monthly_debt IS NULL OR (existing_monthly_debt >= 0 AND existing_monthly_debt <> 'NaN'::numeric)",
            name=op.f("ck_financial_profiles_debt_nonnegative"),
        ),
        sa.CheckConstraint(
            "monthly_expenses IS NULL OR (monthly_expenses >= 0 AND monthly_expenses <> 'NaN'::numeric)",
            name=op.f("ck_financial_profiles_expenses_nonnegative"),
        ),
        sa.CheckConstraint(
            "monthly_income IS NULL OR (monthly_income >= 0 AND monthly_income <> 'NaN'::numeric)",
            name=op.f("ck_financial_profiles_income_nonnegative"),
        ),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["loan_applications.id"],
            name=op.f("fk_financial_profiles_application_id_loan_applications"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_financial_profiles")),
        sa.UniqueConstraint("application_id", name=op.f("uq_financial_profiles_application_id")),
    )
    op.execute("""
        CREATE FUNCTION public.protect_published_loan_product() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF OLD.status IN ('PUBLISHED', 'ARCHIVED') THEN
                IF TG_OP = 'DELETE' THEN
                    RAISE EXCEPTION 'Published product history cannot be deleted' USING ERRCODE='23514';
                END IF;
                IF (to_jsonb(NEW) - ARRAY['status','effective_to','updated_at'])
                   IS DISTINCT FROM (to_jsonb(OLD) - ARRAY['status','effective_to','updated_at']) THEN
                    RAISE EXCEPTION 'Published product configuration is immutable' USING ERRCODE='23514';
                END IF;
                IF NEW.status NOT IN ('PUBLISHED','ARCHIVED') OR
                   (OLD.status = 'ARCHIVED' AND NEW.status <> 'ARCHIVED') OR
                   (OLD.effective_to IS NOT NULL AND NEW.effective_to IS DISTINCT FROM OLD.effective_to) THEN
                    RAISE EXCEPTION 'Invalid published product lifecycle change' USING ERRCODE='23514';
                END IF;
            END IF;
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
        END $$;
        CREATE TRIGGER trg_loan_products_protect_published
        BEFORE UPDATE OR DELETE ON public.loan_products
        FOR EACH ROW EXECUTE FUNCTION public.protect_published_loan_product();
    """)
    op.execute("""
        DO $$
        DECLARE runtime_role name;
        BEGIN
            runtime_role := CASE current_database()
                WHEN 'loanquality_dev' THEN 'loanquality_app'
                WHEN 'loanquality_test' THEN 'loanquality_test_runtime'
                ELSE NULL END;
            IF runtime_role IS NULL THEN RAISE EXCEPTION 'Unexpected migration target'; END IF;
            EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
                public.users, public.roles, public.permissions, public.user_roles,
                public.role_permissions, public.session_families, public.refresh_tokens,
                public.account_tokens, public.applicants, public.loan_products,
                public.loan_applications, public.financial_profiles TO %I', runtime_role);
            EXECUTE format('GRANT SELECT, INSERT ON TABLE
                public.audit_logs, public.application_status_history TO %I', runtime_role);
        END $$;
    """)


def downgrade() -> None:
    arguments = context.get_x_argument(as_dictionary=True)
    if arguments.get("environment") != "test" or arguments.get("allow_test_reset") != "true":
        raise ValueError("Dropping this schema requires test and -x allow_test_reset=true.")
    op.execute("""
        DO $$ BEGIN
            IF current_database() <> 'loanquality_test' THEN
                RAISE EXCEPTION 'Schema rollback is restricted to the isolated test database';
            END IF;
        END $$;
    """)
    op.drop_table("financial_profiles")
    op.drop_index("ix_application_history_timeline", table_name="application_status_history")
    op.drop_table("application_status_history")
    op.drop_index(op.f("ix_refresh_tokens_token_family_id"), table_name="refresh_tokens")
    op.drop_table("refresh_tokens")
    op.drop_index("ix_loan_applications_status_created", table_name="loan_applications")
    op.drop_index("ix_loan_applications_owner_created", table_name="loan_applications")
    op.drop_index(op.f("ix_loan_applications_loan_product_id"), table_name="loan_applications")
    op.drop_table("loan_applications")
    op.drop_index(op.f("ix_user_roles_role_id"), table_name="user_roles")
    op.drop_table("user_roles")
    op.drop_index("ix_session_families_user_revoked", table_name="session_families")
    op.drop_index("ix_session_families_expiry", table_name="session_families")
    op.drop_table("session_families")
    op.drop_index(op.f("ix_role_permissions_permission_id"), table_name="role_permissions")
    op.drop_table("role_permissions")
    op.drop_index("ix_audit_logs_timeline", table_name="audit_logs")
    op.drop_index("ix_audit_logs_target", table_name="audit_logs")
    op.drop_index("ix_audit_logs_request", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_table("applicants")
    op.drop_index("ix_account_tokens_user_purpose", table_name="account_tokens")
    op.drop_table("account_tokens")
    op.drop_table("users")
    op.drop_table("roles")
    op.drop_table("permissions")
    op.drop_index("ix_loan_products_status_effective", table_name="loan_products")
    op.drop_table("loan_products")
    op.execute("DROP FUNCTION public.protect_published_loan_product()")
    # Retain btree_gist: database extensions may support independently managed objects.
