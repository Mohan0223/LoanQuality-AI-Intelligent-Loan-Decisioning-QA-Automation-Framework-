"""Idempotent synthetic reference seeds; never create accounts or passwords."""

import argparse
from datetime import UTC, datetime
from decimal import Decimal
from uuid import NAMESPACE_URL, UUID, uuid5

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.core.config import PROJECT_ROOT
from app.db.targets import assert_connection_target, load_target, target_engine
from app.models import LoanProduct, Permission, Role, RolePermission
from app.models.decisions import DecisionPolicy
from app.services.decision_engine import default_policy

ROLE_PERMISSIONS = {
    "APPLICANT": {
        "profile:manage_own",
        "product:read",
        "loan:create",
        "loan:read_own",
        "loan:update_own",
        "loan:submit_own",
        "loan:withdraw_own",
        "kyc:manage_own",
    },
    "LOAN_OFFICER": {
        "profile:manage_own",
        "product:read",
        "loan:read_assigned",
        "review:read_assigned",
        "review:comment_assigned",
        "review:recommend_assigned",
    },
    "RISK_ANALYST": {
        "profile:manage_own",
        "product:read",
        "risk:read_assigned",
        "risk:assess_assigned",
        "review:read_assigned",
        "review:comment_assigned",
        "review:recommend_assigned",
        "decision:evaluate",
        "policy:simulate",
    },
    "ADMINISTRATOR": {
        "profile:manage_own",
        "product:read",
        "user:manage",
        "role:manage",
        "product:manage",
        "policy:manage",
        "audit:read_redacted",
        "permission:grant",
        "system:read_version",
    },
    "QA_ENGINEER": {"qa:read_reports", "system:read_version", "product:read"},
}
PERMISSIONS = sorted(set().union(*ROLE_PERMISSIONS.values()) | {"decision:override"})
PRODUCTS = (
    ("PERSONAL", "Personal loan", "10000", "500000", 6, 60, "12.0000"),
    ("EDUCATION", "Education loan", "10000", "2000000", 12, 120, "9.0000"),
    ("BUSINESS", "Business loan", "50000", "5000000", 6, 120, "15.0000"),
    ("VEHICLE", "Vehicle loan", "50000", "2000000", 12, 84, "10.0000"),
    ("HOME", "Home loan", "100000", "5000000", 12, 360, "8.5000"),
)


def reference_id(kind: str, code: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"loanquality.example.test/{kind}/{code}")


def seed(environment: str) -> dict[str, int]:
    target = load_target(environment)
    engine = target_engine(target)
    try:
        with engine.begin() as connection:
            assert_connection_target(connection, target)
            head = ScriptDirectory.from_config(
                Config(str(PROJECT_ROOT / "backend/alembic.ini"))
            ).get_current_head()
            if (
                MigrationContext.configure(connection).get_current_revision() != head
                or head is None
            ):
                raise ValueError("Apply the current Alembic head before seeding reference data.")
            for code in sorted(ROLE_PERMISSIONS):
                connection.execute(
                    insert(Role)
                    .values(
                        id=reference_id("role", code),
                        code=code,
                        description=f"Synthetic demonstration role: {code}.",
                    )
                    .on_conflict_do_nothing(index_elements=[Role.code])
                )
            for code in PERMISSIONS:
                connection.execute(
                    insert(Permission)
                    .values(
                        id=reference_id("permission", code),
                        code=code,
                        description=f"Demonstration action {code}; scope checked by the service.",
                    )
                    .on_conflict_do_nothing(index_elements=[Permission.code])
                )
            role_ids = {
                code: identifier
                for code, identifier in connection.execute(select(Role.code, Role.id))
            }
            permission_ids = {
                code: identifier
                for code, identifier in connection.execute(select(Permission.code, Permission.id))
            }
            for role, codes in ROLE_PERMISSIONS.items():
                for code in sorted(codes):
                    connection.execute(
                        insert(RolePermission)
                        .values(
                            role_id=role_ids[role],
                            permission_id=permission_ids[code],
                        )
                        .on_conflict_do_nothing()
                    )
            for code, name, minimum, maximum, low_months, high_months, rate in PRODUCTS:
                connection.execute(
                    insert(LoanProduct)
                    .values(
                        id=reference_id("product", f"{code}/1"),
                        code=code,
                        version=1,
                        name=name,
                        description="Synthetic educational product; not an actual lender offer.",
                        status="PUBLISHED",
                        minimum_amount=Decimal(minimum),
                        maximum_amount=Decimal(maximum),
                        minimum_tenure_months=low_months,
                        maximum_tenure_months=high_months,
                        annual_interest_rate=Decimal(rate),
                        minimum_credit_score=600,
                        required_document_types=[
                            "SYNTHETIC_IDENTITY",
                            "ADDRESS_PROOF",
                            "INCOME_PROOF",
                        ],
                        effective_from=datetime(2026, 1, 1, tzinfo=UTC),
                    )
                    .on_conflict_do_nothing(index_elements=[LoanProduct.code, LoanProduct.version])
                )
            policy = default_policy()
            connection.execute(
                insert(DecisionPolicy)
                .values(
                    id=reference_id("policy", "DEMO-POLICY/1"),
                    code=policy.code,
                    version=1,
                    checksum=policy.checksum,
                    definition=policy.model_dump(mode="json"),
                    effective_from=datetime(2026, 1, 1, tzinfo=UTC),
                    author_id=None,
                )
                .on_conflict_do_nothing(
                    index_elements=[DecisionPolicy.code, DecisionPolicy.version]
                )
            )
            stored_checksum = connection.scalar(
                select(DecisionPolicy.checksum).where(
                    DecisionPolicy.code == policy.code, DecisionPolicy.version == 1
                )
            )
            if stored_checksum != policy.checksum:
                raise ValueError("The published seed policy differs; never overwrite its history.")
            return {
                "roles": int(connection.scalar(select(func.count()).select_from(Role)) or 0),
                "permissions": int(
                    connection.scalar(select(func.count()).select_from(Permission)) or 0
                ),
                "products": int(
                    connection.scalar(select(func.count()).select_from(LoanProduct)) or 0
                ),
            }
    finally:
        engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--environment", required=True, choices=["development", "test"])
    result = seed(parser.parse_args().environment)
    print(
        f"Synthetic reference data ready: {result}. No user accounts or login credentials created."
    )
