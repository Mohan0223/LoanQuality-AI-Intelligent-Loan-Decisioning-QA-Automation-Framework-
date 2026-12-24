"""Opt-in destructive migration rehearsal restricted to empty synthetic test data."""

import argparse
from argparse import Namespace

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text

from app.core.config import PROJECT_ROOT
from app.db.seed import PRODUCTS, reference_id, seed
from app.db.targets import assert_connection_target, load_target, target_engine


def verify_test_migration_cycle(*, allow_test_schema_reset: bool) -> None:
    if not allow_test_schema_reset:
        raise ValueError("This removes test schema/reference data; explicit opt-in is required.")
    target = load_target("test")
    engine = target_engine(target)
    try:
        with engine.connect() as connection:
            assert_connection_target(connection, target)
            empty_required = (
                "users",
                "applicants",
                "loan_applications",
                "financial_profiles",
                "audit_logs",
                "application_status_history",
                "session_families",
                "refresh_tokens",
                "account_tokens",
                "user_roles",
                "notifications",
                "auth_rate_limits",
                "idempotency_requests",
                "kyc_cases",
                "kyc_documents",
                "kyc_verifications",
                "kyc_provider_attempts",
                "synthetic_identity_claims",
                "mock_provider_controls",
                "decision_assignments",
                "decision_provider_attempts",
                "loan_decisions",
                "decision_executions",
                "review_assignments",
                "review_override_grants",
                "review_resolutions",
                "review_events",
                "review_evidence_requests",
                "review_evidence_submissions",
                "review_evidence_verifications",
                "review_evidence_acceptances",
            )
            for table in empty_required:
                # Identifiers come only from the fixed source-code allowlist above.
                count = connection.scalar(text(f'SELECT count(*) FROM public."{table}"'))
                if count != 0:
                    raise ValueError("Test reset refused: persisted non-reference rows exist.")
            product_ids = set(connection.execute(text("SELECT id FROM loan_products")).scalars())
            known_products = {reference_id("product", f"{product[0]}/1") for product in PRODUCTS}
            if product_ids - known_products:
                raise ValueError("Test reset refused: non-seed product versions exist.")
            policy_ids = set(connection.execute(text("SELECT id FROM decision_policies")).scalars())
            if policy_ids - {reference_id("policy", "DEMO-POLICY/1")}:
                raise ValueError("Test reset refused: non-seed policy versions exist.")
        config = Config(str(PROJECT_ROOT / "backend/alembic.ini"))
        config.cmd_opts = Namespace(x=["environment=test", "allow_test_reset=true"])
        command.downgrade(config, "base")
        try:
            with engine.connect() as connection:
                assert_connection_target(connection, target)
                if set(inspect(connection).get_table_names()) != {"alembic_version"}:
                    raise ValueError("Rollback left unexpected application tables.")
                if MigrationContext.configure(connection).get_current_revision() is not None:
                    raise ValueError("Rollback did not clear the migration revision.")
        finally:
            # Restore the test foundation even if the rollback inspection fails.
            command.upgrade(config, "head")
            counts = seed("test")
        print(f"Test-only migration cycle passed: base -> head; restored reference data {counts}.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-test-schema-reset", action="store_true")
    verify_test_migration_cycle(allow_test_schema_reset=parser.parse_args().allow_test_schema_reset)
