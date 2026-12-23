"""Dry-run-first retention of encrypted synthetic content; keep its provenance."""

import argparse
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import Connection, text

from app.core.kyc_config import KycSettings
from app.db.targets import assert_connection_target, load_target, target_engine

ELIGIBLE = """
    SELECT d.id, d.application_id,
           CASE WHEN d.expires_on < :expiry_cutoff THEN 'RETENTION_EXPIRED'
                ELSE 'RETENTION_SUPERSEDED' END AS reason
    FROM kyc_documents d
    WHERE d.encrypted_content IS NOT NULL
      AND (d.expires_on < :expiry_cutoff OR (
          d.created_at < :created_cutoff
          AND EXISTS (SELECT 1 FROM kyc_documents newer
                      WHERE newer.application_id=d.application_id
                        AND newer.document_type=d.document_type AND newer.version>d.version)
          AND NOT EXISTS (SELECT 1 FROM kyc_verifications v,
                          jsonb_array_elements(v.document_snapshot) evidence
                          WHERE v.application_id=d.application_id AND v.status='VERIFIED'
                            AND evidence->>'id'=d.id::text)))
      AND NOT EXISTS (SELECT 1 FROM kyc_verifications v,
                      jsonb_array_elements(v.document_snapshot) evidence
                      WHERE v.application_id=d.application_id AND v.status='PENDING'
                        AND evidence->>'id'=d.id::text)
    ORDER BY d.created_at, d.id LIMIT :batch_size
"""


def purge_batch(
    connection: Connection,
    *,
    retention_days: int,
    apply: bool = False,
    batch_size: int = 100,
    now: datetime | None = None,
) -> list[dict[str, str]]:
    if not 1 <= retention_days <= 365 or not 1 <= batch_size <= 100:
        raise ValueError("Retention days or batch size is outside the allowed bounds.")
    current = now if now is not None else datetime.now(UTC)
    if current.tzinfo is None:
        raise ValueError("Retention requires an aware UTC time.")
    current = current.astimezone(UTC)
    parameters = {
        "expiry_cutoff": current.date() - timedelta(days=retention_days),
        "created_cutoff": current - timedelta(days=retention_days),
        "batch_size": batch_size,
    }
    candidates = connection.execute(text(ELIGIBLE), parameters).mappings().all()
    results: list[dict[str, str]] = []
    for candidate in candidates:
        if apply:
            # Verification/upload claimers take this same loan lock before their
            # document snapshot. Recheck after acquiring it to close the race.
            connection.execute(
                text("SELECT id FROM loan_applications WHERE id=:id FOR UPDATE"),
                {"id": candidate["application_id"]},
            )
            eligible_now = connection.execute(text(ELIGIBLE), parameters).mappings().all()
            if not any(row["id"] == candidate["id"] for row in eligible_now):
                continue
            connection.execute(
                text(
                    "UPDATE kyc_documents SET encrypted_content=NULL, purged_at=:now WHERE id=:id"
                ),
                {"now": current, "id": candidate["id"]},
            )
            connection.execute(
                text(
                    "INSERT INTO audit_logs (id, event_name, target_type, target_id, "
                    "request_id, details) VALUES (:id, 'kyc.document_purged', 'kyc_document', "
                    ":target, :request, jsonb_build_object('reason_code', CAST(:reason AS text)))"
                ),
                {
                    "id": uuid4(),
                    "target": candidate["id"],
                    "request": f"retention-{uuid4().hex}",
                    "reason": candidate["reason"],
                },
            )
        results.append({"document_id": str(candidate["id"]), "reason_code": candidate["reason"]})
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", required=True, choices=("development", "test"))
    parser.add_argument(
        "--apply", action="store_true", help="Purge eligible encrypted bytes; default only reports."
    )
    arguments = parser.parse_args()
    target = load_target(arguments.environment)
    settings = KycSettings.for_environment(target.environment)
    engine = target_engine(target)
    try:
        with engine.begin() as connection:
            assert_connection_target(connection, target)
            results = purge_batch(
                connection, retention_days=settings.retention_days, apply=arguments.apply
            )
        print({"mode": "apply" if arguments.apply else "dry_run", "eligible_documents": results})
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
