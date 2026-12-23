"""Keep policy publication idempotency in its own immutable policy scope.

Revision ID: 0006_policy_publication_keys
Revises: 0005_decision_engine
"""

import sqlalchemy as sa
from alembic import context, op

revision = "0006_policy_publication_keys"
down_revision = "0005_decision_engine"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("decision_policies", sa.Column("idempotency_key", sa.String(128), nullable=True))
    op.create_unique_constraint(
        "uq_decision_policies_author_key", "decision_policies", ["author_id", "idempotency_key"]
    )
    op.create_check_constraint(
        "ck_decision_policies_publication_key_consistent",
        "decision_policies",
        "(author_id IS NULL)=(idempotency_key IS NULL)",
    )


def downgrade() -> None:
    arguments = context.get_x_argument(as_dictionary=True)
    if arguments.get("environment") != "test" or arguments.get("allow_test_reset") != "true":
        raise ValueError("Removing policy keys requires test and -x allow_test_reset=true.")
    op.execute("""DO $$ BEGIN IF current_database()<>'loanquality_test' THEN
        RAISE EXCEPTION 'Schema rollback requires the isolated test database'; END IF; END $$;""")
    op.drop_constraint(
        "ck_decision_policies_publication_key_consistent", "decision_policies", type_="check"
    )
    op.drop_constraint("uq_decision_policies_author_key", "decision_policies", type_="unique")
    op.drop_column("decision_policies", "idempotency_key")
