"""Account security versions, rate limits and encrypted notification delivery.

Revision ID: 0002_authentication
Revises: 0001_initial_schema
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "0002_authentication"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Preserve existing accounts and bind newly issued recovery credentials to versions."""
    op.add_column("users", sa.Column("privacy_accepted_at", sa.DateTime(timezone=True)))
    op.add_column(
        "account_tokens",
        sa.Column(
            "issued_security_version", sa.Integer(), server_default=sa.text("1"), nullable=False
        ),
    )
    op.add_column("account_tokens", sa.Column("revoked_at", sa.DateTime(timezone=True)))
    op.create_check_constraint(
        op.f("ck_account_tokens_security_version_positive"),
        "account_tokens",
        "issued_security_version >= 1",
    )
    op.create_check_constraint(
        op.f("ck_account_tokens_revocation_time"),
        "account_tokens",
        "revoked_at IS NULL OR revoked_at >= created_at",
    )
    op.create_table(
        "auth_rate_limits",
        sa.Column("bucket_key", sa.String(64), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("window_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "bucket_key ~ '^[0-9a-f]{64}$'", name=op.f("ck_auth_rate_limits_bucket_key_format")
        ),
        sa.CheckConstraint(
            "attempt_count >= 1", name=op.f("ck_auth_rate_limits_attempt_count_positive")
        ),
        sa.PrimaryKeyConstraint("bucket_key", name=op.f("pk_auth_rate_limits")),
    )
    op.create_index("ix_auth_rate_limits_expiry", "auth_rate_limits", ["window_expires_at"])
    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("recipient", sa.String(254), nullable=False),
        sa.Column("template", sa.String(32), nullable=False),
        sa.Column("dedup_key", sa.String(128), nullable=False),
        sa.Column("payload_encrypted", sa.Text()),
        sa.Column("status", sa.String(16), server_default="PENDING", nullable=False),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("claim_id", sa.Uuid()),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("last_error_code", sa.String(64)),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "template IN ('VERIFY_EMAIL', 'RESET_PASSWORD')",
            name=op.f("ck_notifications_template_allowed"),
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'SENDING', 'SENT', 'FAILED')",
            name=op.f("ck_notifications_status_allowed"),
        ),
        sa.CheckConstraint("attempts >= 0", name=op.f("ck_notifications_attempts_nonnegative")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_notifications_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
        sa.UniqueConstraint("dedup_key", name=op.f("uq_notifications_dedup_key")),
    )
    op.create_index(op.f("ix_notifications_user_id"), "notifications", ["user_id"])
    op.create_index("ix_notifications_delivery", "notifications", ["status", "next_attempt_at"])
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
                public.auth_rate_limits, public.notifications TO %I', runtime_role);
        END $$;
    """)


def downgrade() -> None:
    """Permit schema removal only through the explicit isolated test rehearsal."""
    arguments = context.get_x_argument(as_dictionary=True)
    if arguments.get("environment") != "test" or arguments.get("allow_test_reset") != "true":
        raise ValueError(
            "Dropping authentication schema requires test and -x allow_test_reset=true."
        )
    op.execute("""
        DO $$ BEGIN
            IF current_database() <> 'loanquality_test' THEN
                RAISE EXCEPTION 'Schema rollback is restricted to the isolated test database';
            END IF;
        END $$;
    """)
    op.drop_index("ix_notifications_delivery", table_name="notifications")
    op.drop_index(op.f("ix_notifications_user_id"), table_name="notifications")
    op.drop_table("notifications")
    op.drop_index("ix_auth_rate_limits_expiry", table_name="auth_rate_limits")
    op.drop_table("auth_rate_limits")
    op.drop_constraint(op.f("ck_account_tokens_revocation_time"), "account_tokens", type_="check")
    op.drop_constraint(
        op.f("ck_account_tokens_security_version_positive"), "account_tokens", type_="check"
    )
    op.drop_column("account_tokens", "revoked_at")
    op.drop_column("account_tokens", "issued_security_version")
    op.drop_column("users", "privacy_accepted_at")
