"""Retention removes only eligible encrypted bytes and preserves provenance."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from test_authentication import AuthAPI
from test_kyc_domain import anyio_backend as anyio_backend
from test_kyc_domain import api as api
from test_kyc_domain import full_set, metadata, template, upload
from test_kyc_domain import owner as owner
from test_kyc_domain import sessions as sessions
from test_loans import change

from app.db.kyc_retention import purge_batch
from app.models import AuditLog, KycDocument, KycVerification
from app.services.mock_providers import ProviderReport, ProviderRunner

pytestmark = pytest.mark.anyio


async def test_retention_dry_run_and_apply_keep_current_bytes_and_history(owner: AuthAPI) -> None:
    path, case = await full_set(owner, identity="SYN-ID-RETENTION")
    old = next(
        doc for doc in case["documents"]["items"] if doc["document_type"] == "SYNTHETIC_IDENTITY"
    )
    values = metadata(days=366, identity="SYN-ID-RETENTION")
    replaced = await upload(
        owner.client, path, values, await template(owner.client, path, values), case["row_version"]
    )
    assert replaced.status_code == 201
    case = replaced.json()["data"]["case"]
    expired_values = metadata("ADDRESS_PROOF", days=-31, identity="SYN-ID-RETENTION")
    expired = await upload(
        owner.client,
        path,
        expired_values,
        await template(owner.client, path, expired_values),
        case["row_version"],
    )
    assert expired.status_code == 201
    expired_id = UUID(expired.json()["data"]["document"]["id"])
    now = datetime.now(UTC)
    with owner.sessions() as session:
        previous = session.get(KycDocument, UUID(old["id"]))
        assert previous is not None
        previous.created_at = now - timedelta(days=31)
        session.commit()
    with owner.sessions() as session:
        preview = purge_batch(session.connection(), retention_days=30, now=now)
        assert {entry["document_id"] for entry in preview} == {old["id"], str(expired_id)}
        assert all(
            row.encrypted_content is not None for row in session.scalars(select(KycDocument))
        )
        session.rollback()
    with owner.sessions() as session:
        applied = purge_batch(session.connection(), retention_days=30, now=now, apply=True)
        assert applied == preview
        session.commit()
    with owner.sessions() as session:
        documents = list(session.scalars(select(KycDocument)))
        assert len(documents) == 5
        purged = {str(doc.id) for doc in documents if doc.purged_at is not None}
        assert purged == {old["id"], str(expired_id)}
        assert all(doc.encrypted_content is None for doc in documents if str(doc.id) in purged)
        assert all(doc.sha256 and doc.download_name for doc in documents)
        events = list(
            session.scalars(select(AuditLog).where(AuditLog.event_name == "kyc.document_purged"))
        )
        assert len(events) == 2
    assert (await owner.client.get(path + "/documents/" + old["id"])).status_code == 410


async def test_retention_preserves_pending_evidence(
    owner: AuthAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, case = await full_set(owner, identity="SYN-ID-RETAIN-CLAIM")
    now = datetime.now(UTC)
    with owner.sessions() as session:
        for row in session.scalars(select(KycDocument)):
            row.created_at = now - timedelta(days=60)
        session.commit()

    def interrupted(*args: object, **kwargs: object) -> ProviderReport:
        raise RuntimeError("Synthetic interrupted provider")

    original = ProviderRunner.run
    monkeypatch.setattr(ProviderRunner, "run", interrupted)
    response = await change(
        owner.client, "POST", path + "/verify", {}, case["row_version"], uuid4().hex
    )
    assert response.status_code == 500
    with owner.sessions() as session:
        assert list(session.scalars(select(KycVerification)))[0].status == "PENDING"
        for row in session.scalars(select(KycDocument)):
            row.expires_on = now.date() - timedelta(days=40)
        session.commit()
        assert purge_batch(session.connection(), retention_days=30, now=now, apply=True) == []
    monkeypatch.setattr(ProviderRunner, "run", original)


async def test_retention_keeps_superseded_unexpired_verified_content(owner: AuthAPI) -> None:
    path, case = await full_set(owner, identity="SYN-ID-VERIFIED-RETAIN")
    verified = await change(
        owner.client, "POST", path + "/verify", {}, case["row_version"], uuid4().hex
    )
    assert verified.status_code == 200
    case = verified.json()["data"]["case"]
    original = next(
        doc for doc in case["documents"]["items"] if doc["document_type"] == "SYNTHETIC_IDENTITY"
    )
    values = metadata(identity="SYN-ID-VERIFIED-RETAIN", days=366)
    replaced = await upload(
        owner.client, path, values, await template(owner.client, path, values), case["row_version"]
    )
    assert replaced.status_code == 201
    now = datetime.now(UTC)
    with owner.sessions() as session:
        document = session.get(KycDocument, UUID(original["id"]))
        assert document is not None
        document.created_at = now - timedelta(days=60)
        session.commit()
        assert purge_batch(session.connection(), retention_days=30, now=now, apply=True) == []
        assert document.encrypted_content is not None


@pytest.mark.parametrize("days,size", [(0, 100), (366, 100), (30, 0), (30, 101)])
async def test_retention_rejects_invalid_configuration(
    owner: AuthAPI, days: int, size: int
) -> None:
    with owner.sessions() as session, pytest.raises(ValueError):
        purge_batch(session.connection(), retention_days=days, batch_size=size)
