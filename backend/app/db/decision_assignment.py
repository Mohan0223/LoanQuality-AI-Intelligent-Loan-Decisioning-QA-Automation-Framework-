"""Explicit project-owner configuration of a scoped recovery evaluator; no role grants."""

import argparse
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.targets import assert_connection_target, load_target, target_engine
from app.models import AuditLog, LoanApplication, Permission, Role, RolePermission, User, UserRole
from app.models.decisions import DecisionAssignment, DecisionExecution
from app.services.decisions import DecisionService


def assign(
    environment: str, application_id: UUID, evaluator_id: UUID, *, replace: bool = False
) -> bool:
    target = load_target(environment)
    engine = target_engine(target)
    try:
        with engine.connect() as connection:
            assert_connection_target(connection, target)
            connection.rollback()
            with Session(bind=connection) as session, session.begin():
                actor = session.scalar(
                    select(User).where(User.id == evaluator_id).with_for_update()
                )
                if actor is None or not actor.is_active or not actor.email_verified:
                    raise ValueError("Choose an active verified evaluator.")
                granted = session.scalar(
                    select(Role.id)
                    .join(UserRole, UserRole.role_id == Role.id)
                    .join(RolePermission, RolePermission.role_id == Role.id)
                    .join(Permission, Permission.id == RolePermission.permission_id)
                    .where(
                        UserRole.user_id == evaluator_id,
                        Role.code == "RISK_ANALYST",
                        Permission.code == "decision:evaluate",
                    )
                )
                if granted is None:
                    raise ValueError(
                        "The evaluator needs its existing Risk Analyst/evaluate permission."
                    )
                loan = session.scalar(
                    select(LoanApplication)
                    .where(LoanApplication.id == application_id)
                    .with_for_update()
                )
                if loan is None or loan.status not in {
                    "SUBMITTED",
                    "PROCESSING_ERROR",
                    "VALIDATING",
                    "KYC_PENDING",
                    "RISK_ASSESSMENT",
                    "FRAUD_CHECK",
                    "DECISION_PENDING",
                }:
                    raise ValueError(
                        "Only stranded or failed application processing can be assigned."
                    )
                active = session.scalar(
                    select(DecisionExecution).where(
                        DecisionExecution.application_id == application_id,
                        DecisionExecution.status == "RUNNING",
                    )
                )
                if active is not None and active.lease_expires_at > DecisionService.now():
                    raise ValueError("Wait for the current claim to complete or expire.")
                existing = session.get(DecisionAssignment, application_id)
                if existing and existing.evaluator_id == evaluator_id:
                    return False
                if existing and not replace:
                    raise ValueError("Replacing an evaluator requires explicit --replace.")
                if existing:
                    existing.evaluator_id = evaluator_id
                else:
                    session.add(
                        DecisionAssignment(application_id=application_id, evaluator_id=evaluator_id)
                    )
                session.add(
                    AuditLog(
                        event_name="decision.assignment_configured",
                        target_type="loan_application",
                        target_id=application_id,
                        request_id="assignment-" + uuid4().hex,
                        details={
                            "evaluator_id": str(evaluator_id),
                            "source": "GUARDED_OWNER_CONFIGURATION",
                        },
                    )
                )
                return True
    finally:
        engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", required=True, choices=("development", "test"))
    parser.add_argument("--application-id", required=True, type=UUID)
    parser.add_argument("--evaluator-id", required=True, type=UUID)
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    print(
        {
            "assignment_changed": assign(
                args.environment, args.application_id, args.evaluator_id, replace=args.replace
            )
        }
    )
