"""Synthetic KYC HTTP persistence, scoped evidence and durable failure semantics."""

import hashlib
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import func, select
from test_authentication import AuthAPI, bootstrap, fixture_user, login, safe_error
from test_loans import anyio_backend as anyio_backend
from test_loans import api as api
from test_loans import change, create
from test_loans import owner as owner
from test_loans import sessions as sessions

from app.models import LoanApplication
from app.models.kyc import (
    KycCase,
    KycDocument,
    KycVerification,
    MockProviderControl,
    SyntheticIdentityClaim,
)
from app.services.mock_providers import ProviderReport, ProviderRunner

pytestmark = pytest.mark.anyio


def metadata(
    category: str = "SYNTHETIC_IDENTITY",
    format: str = "pdf",
    *,
    identity: str = "SYN-ID-DOMAIN1",
    days: int = 365,
) -> dict[str, str]:
    return {
        "document_type": category,
        "synthetic_identity_reference": identity,
        "expires_on": (datetime.now(UTC).date() + timedelta(days=days)).isoformat(),
        "format": format,
    }


async def template(client: httpx.AsyncClient, path: str, values: dict[str, str]) -> bytes:
    response = await client.get(
        path + "/templates/" + values["document_type"],
        params={key: value for key, value in values.items() if key != "document_type"},
    )
    assert response.status_code == 200
    return response.content


async def upload(
    client: httpx.AsyncClient,
    path: str,
    values: dict[str, str],
    content: bytes,
    version: int,
    key: str | None = None,
    filename: str | None = None,
    media_type: str | None = None,
) -> httpx.Response:
    headers = {
        "Origin": "http://127.0.0.1:5173",
        "X-CSRF-Token": client.cookies.get("lqa_csrf") or await bootstrap(client),
        "If-Match": f'"{version}"',
        "Idempotency-Key": key or uuid4().hex,
        "X-File-Name": filename or "SYN-fixture." + values["format"],
        "Content-Type": media_type
        or {"pdf": "application/pdf", "png": "image/png", "jpeg": "image/jpeg"}[values["format"]],
    }
    return await client.post(path + "/documents", params=values, content=content, headers=headers)


async def full_set(
    owner: AuthAPI, identity: str = "SYN-ID-DOMAIN1", days: int = 365
) -> tuple[str, dict[str, Any]]:
    loan = await create(owner)
    path = f"/api/v1/kyc/{loan['id']}"
    case: dict[str, Any] = (await owner.client.get(path + "/status")).json()["data"]
    for category, format in (
        ("SYNTHETIC_IDENTITY", "pdf"),
        ("ADDRESS_PROOF", "png"),
        ("INCOME_PROOF", "jpeg"),
    ):
        values = metadata(category, format, identity=identity, days=days)
        content = await template(owner.client, path, values)
        response = await upload(owner.client, path, values, content, case["row_version"])
        assert response.status_code == 201
        case = response.json()["data"]["case"]
    return path, case


async def test_three_formats_private_encryption_verify_and_replay(owner: AuthAPI) -> None:
    loan = await create(owner)
    path = f"/api/v1/kyc/{loan['id']}"
    absent = await owner.client.get(path + "/status")
    assert absent.headers["ETag"] == '"0"' and absent.json()["data"]["status"] == "NOT_SUBMITTED"
    version = 0
    first: tuple[dict[str, str], bytes, str, dict[str, Any]] | None = None
    for category, format in (
        ("SYNTHETIC_IDENTITY", "pdf"),
        ("ADDRESS_PROOF", "png"),
        ("INCOME_PROOF", "jpeg"),
    ):
        values = metadata(category, format)
        content = await template(owner.client, path, values)
        key = uuid4().hex
        response = await upload(owner.client, path, values, content, version, key)
        assert response.status_code == 201
        payload = response.json()["data"]
        document = payload["document"]
        assert document["sha256"] == hashlib.sha256(content).hexdigest()
        with owner.sessions() as session:
            row = session.get(KycDocument, UUID(document["id"]))
            assert row is not None and row.encrypted_content != content
            assert (
                row.encrypted_content is not None
                and b"SYNTHETIC QA DOCUMENT" not in row.encrypted_content
            )
        downloaded = await owner.client.get(path + "/documents/" + document["id"])
        assert downloaded.content == content
        assert downloaded.headers["Cache-Control"] == "no-store"
        assert downloaded.headers["X-Content-Type-Options"] == "nosniff"
        assert document["download_name"] in downloaded.headers["Content-Disposition"]
        if first is None:
            first = values, content, key, payload
        version = payload["case"]["row_version"]
    assert first is not None
    replay_upload = await upload(owner.client, path, first[0], first[1], 0, first[2])
    assert replay_upload.json()["data"] == first[3]
    assert replay_upload.headers["Idempotent-Replayed"] == "true"
    key = uuid4().hex
    verified = await change(owner.client, "POST", path + "/verify", {}, version, key)
    assert verified.status_code == 200
    result = verified.json()["data"]
    assert result["case"]["status"] == "VERIFIED" and not result["case"]["assessment_available"]
    assert result["verification"]["attempt_count"] == 1
    again = await change(owner.client, "POST", path + "/verify", {}, version, key)
    assert again.json()["data"] == result and again.headers["Idempotent-Replayed"] == "true"
    status = (await owner.client.get(path + "/status")).json()["data"]
    assert status["status"] == "VERIFIED"
    assert status["loan_status"] == "DRAFT"
    with owner.sessions() as session:
        assert session.scalar(select(func.count()).select_from(SyntheticIdentityClaim)) == 1
        assert session.scalar(select(func.count()).select_from(KycVerification)) == 1


@pytest.mark.parametrize(
    ("scenario", "status", "attempts"),
    [
        ("HTTP_503", 503, 3),
        ("TIMEOUT", 503, 3),
        ("HTTP_401", 503, 1),
        ("MALFORMED_JSON", 503, 1),
        ("TRANSIENT_THEN_SUCCESS", 200, 2),
        ("FAILED", 200, 1),
        ("MANUAL_REVIEW", 200, 1),
    ],
)
async def test_provider_failures_are_durable_and_not_fraud(
    owner: AuthAPI, scenario: str, status: int, attempts: int
) -> None:
    path, case = await full_set(owner)
    identifier = UUID(str(case["application_id"]))
    with owner.sessions() as session:
        session.add(
            MockProviderControl(
                application_id=identifier, provider_kind="IDENTITY", scenario=scenario
            )
        )
        session.commit()
    key = uuid4().hex
    response = await change(owner.client, "POST", path + "/verify", {}, case["row_version"], key)
    assert response.status_code == status
    data = response.json()["data"]
    assert data["verification"]["attempt_count"] == attempts
    expected = (
        "SERVICE_UNAVAILABLE"
        if status == 503
        else {"FAILED": "FAILED", "MANUAL_REVIEW": "MANUAL_REVIEW"}.get(scenario, "VERIFIED")
    )
    assert data["case"]["status"] == expected
    replay = await change(owner.client, "POST", path + "/verify", {}, case["row_version"], key)
    assert replay.status_code == status and replay.json()["data"] == data
    if status == 503:
        with owner.sessions() as session:
            control = session.get(MockProviderControl, (identifier, "IDENTITY"))
            assert control is not None
            control.scenario = "SUCCESS"
            session.commit()
        retried = await change(
            owner.client, "POST", path + "/retry", {}, data["case"]["row_version"], uuid4().hex
        )
        assert retried.status_code == 200 and retried.json()["data"]["case"]["status"] == "VERIFIED"
        original = await change(
            owner.client, "POST", path + "/verify", {}, case["row_version"], key
        )
        assert original.status_code == 503 and original.json()["data"] == data


async def test_missing_expired_and_mismatched_evidence_are_explicit(owner: AuthAPI) -> None:
    loan = await create(owner)
    missing_path = f"/api/v1/kyc/{loan['id']}"
    missing = await change(owner.client, "POST", missing_path + "/verify", {}, 0, uuid4().hex)
    assert (
        missing.status_code == 200 and missing.json()["data"]["case"]["status"] == "MANUAL_REVIEW"
    )
    expired_path, case = await full_set(owner, days=-1)
    expired = await change(
        owner.client, "POST", expired_path + "/verify", {}, case["row_version"], uuid4().hex
    )
    assert expired.status_code == 200 and expired.json()["data"]["case"]["status"] == "EXPIRED"
    document = case["documents"]["items"][0]
    safe_error(await owner.client.get(expired_path + "/documents/" + document["id"]), 410)


@pytest.mark.parametrize(
    ("filename", "media", "corrupt", "expected"),
    [
        ("../SYN-file.pdf", "application/pdf", False, 422),
        ("SYN-file.pdf:stream", "application/pdf", False, 422),
        ("SYN-file.exe", "application/pdf", False, 415),
        ("SYN-file.pdf", "image/png", False, 415),
        ("SYN-file.pdf", "application/pdf", True, 422),
    ],
)
async def test_upload_rejects_forgery_without_saving(
    owner: AuthAPI, filename: str, media: str, corrupt: bool, expected: int
) -> None:
    loan = await create(owner)
    path = f"/api/v1/kyc/{loan['id']}"
    values = metadata()
    content = await template(owner.client, path, values)
    if corrupt:
        content += b"forged"
    response = await upload(
        owner.client, path, values, content, 0, filename=filename, media_type=media
    )
    assert response.status_code == expected
    assert (await owner.client.get(path + "/status")).json()["data"]["row_version"] == 0


async def test_bound_authorization_precedes_body_consumption_and_other_owner_reads(
    owner: AuthAPI,
) -> None:
    loan = await create(owner)
    path = f"/api/v1/kyc/{loan['id']}"
    consumed = False

    async def untrusted_body() -> AsyncIterator[bytes]:
        nonlocal consumed
        consumed = True
        yield b"not a document"

    denied = await owner.client.post(
        path + "/documents",
        params=metadata(),
        content=untrusted_body(),
        headers={
            "Content-Type": "application/pdf",
            "X-File-Name": "SYN-fixture.pdf",
            "If-Match": '"0"',
            "Idempotency-Key": uuid4().hex,
        },
    )
    assert denied.status_code == 403 and not consumed
    _, email = fixture_user(owner)
    async with httpx.AsyncClient(
        transport=owner.client._transport, base_url="http://testserver"
    ) as other:
        await bootstrap(other)
        assert (await login(other, email)).status_code == 200
        safe_error(await other.get(path + "/status"), 404)
        safe_error(await other.get(path + "/documents"), 404)
    _, staff = fixture_user(owner, "ADMINISTRATOR")
    assert (await login(owner.client, staff)).status_code == 200
    safe_error(await owner.client.get(path + "/status"), 403)


@pytest.mark.parametrize("change_kind", ["evidence", "withdrawal"])
async def test_provider_reply_cannot_overwrite_changed_case_or_withdrawal(
    owner: AuthAPI, monkeypatch: pytest.MonkeyPatch, change_kind: str
) -> None:
    path, case = await full_set(owner)
    identifier = UUID(str(case["application_id"]))
    original = ProviderRunner.run

    def mutate_then_reply(runner: ProviderRunner, *args: Any, **kwargs: Any) -> ProviderReport:
        with owner.sessions() as session:
            if change_kind == "evidence":
                current = session.get(KycCase, identifier)
                assert current is not None
                current.row_version += 1
                current.evidence_version += 1
            else:
                application = session.get(LoanApplication, identifier)
                assert application is not None
                application.status = "WITHDRAWN"
                application.row_version += 1
            session.commit()
        return original(runner, *args, **kwargs)

    monkeypatch.setattr(ProviderRunner, "run", mutate_then_reply)
    response = await change(
        owner.client, "POST", path + "/verify", {}, case["row_version"], uuid4().hex
    )
    assert response.status_code == 503
    assert response.json()["data"]["verification"]["status"] == "SERVICE_UNAVAILABLE"
    assert response.json()["data"]["case"]["status"] != "VERIFIED"
    with owner.sessions() as session:
        assert session.scalar(select(func.count()).select_from(SyntheticIdentityClaim)) == 0


async def test_upload_revision_key_and_duplicate_checks_do_not_change_evidence(
    owner: AuthAPI,
) -> None:
    loan = await create(owner)
    path = f"/api/v1/kyc/{loan['id']}"
    values = metadata()
    content = await template(owner.client, path, values)
    key = uuid4().hex
    uploaded = await upload(owner.client, path, values, content, 0, key)
    assert uploaded.status_code == 201
    new_values = metadata(days=366)
    new_content = await template(owner.client, path, new_values)
    stale = await upload(owner.client, path, new_values, new_content, 0)
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "revision_conflict"
    changed = await upload(owner.client, path, new_values, new_content, 1, key)
    assert changed.status_code == 409 and changed.json()["error"]["code"] == "idempotency_conflict"
    duplicate = await upload(owner.client, path, values, content, 1)
    assert (
        duplicate.status_code == 409 and duplicate.json()["error"]["code"] == "duplicate_document"
    )
    status = (await owner.client.get(path + "/status")).json()["data"]
    assert status["row_version"] == 1 and status["evidence_version"] == 1
    assert status["documents"]["total"] == 1


@pytest.mark.parametrize(
    "body",
    [
        {"verification_status": "VERIFIED"},
        {"scenario": "SUCCESS"},
        {"provider_reference": "MOCK-FAKE"},
        {"outcome": "VERIFIED"},
    ],
)
async def test_applicant_cannot_select_a_provider_result(
    owner: AuthAPI, body: dict[str, object]
) -> None:
    loan = await create(owner)
    path = f"/api/v1/kyc/{loan['id']}"
    safe_error(await change(owner.client, "POST", path + "/verify", body, 0, uuid4().hex), 422)
    assert (await owner.client.get(path + "/status")).json()["data"]["row_version"] == 0


async def test_empty_and_chunked_oversized_uploads_are_rejected(owner: AuthAPI) -> None:
    loan = await create(owner)
    path = f"/api/v1/kyc/{loan['id']}"
    values = metadata()
    empty = await upload(owner.client, path, values, b"", 0)
    assert empty.status_code == 400

    async def oversized() -> AsyncIterator[bytes]:
        for _ in range(6):
            yield b"x" * (1024 * 1024)

    headers = {
        "Origin": "http://127.0.0.1:5173",
        "X-CSRF-Token": owner.client.cookies.get("lqa_csrf") or await bootstrap(owner.client),
        "If-Match": '"0"',
        "Idempotency-Key": uuid4().hex,
        "X-File-Name": "SYN-fixture.pdf",
        "Content-Type": "application/pdf",
    }
    response = await owner.client.post(
        path + "/documents", params=values, content=oversized(), headers=headers
    )
    assert response.status_code == 413
    assert (await owner.client.get(path + "/status")).json()["data"]["row_version"] == 0


async def test_today_is_valid_and_current_identity_mismatch_is_not_verified(owner: AuthAPI) -> None:
    path, case = await full_set(owner, days=0)
    response = await change(
        owner.client, "POST", path + "/verify", {}, case["row_version"], uuid4().hex
    )
    assert response.status_code == 200 and response.json()["data"]["case"]["status"] == "VERIFIED"
    other_path, other = await full_set(owner, identity="SYN-ID-MIXED1")
    values = metadata("INCOME_PROOF", "jpeg", identity="SYN-ID-MIXED2")
    content = await template(owner.client, other_path, values)
    replaced = await upload(owner.client, other_path, values, content, other["row_version"])
    assert replaced.status_code == 201
    mismatch = await change(
        owner.client,
        "POST",
        other_path + "/verify",
        {},
        replaced.json()["data"]["case"]["row_version"],
        uuid4().hex,
    )
    assert mismatch.status_code == 200
    assert mismatch.json()["data"]["case"]["status"] == "FAILED"
    assert mismatch.json()["data"]["verification"]["reason_codes"] == ["DOCUMENT_IDENTITY_MISMATCH"]


async def test_another_owner_duplicate_identity_is_review_without_information_leak(
    owner: AuthAPI,
) -> None:
    first_path, first_case = await full_set(owner, identity="SYN-ID-SHARED1")
    verified = await change(
        owner.client, "POST", first_path + "/verify", {}, first_case["row_version"], uuid4().hex
    )
    assert verified.status_code == 200 and verified.json()["data"]["case"]["status"] == "VERIFIED"
    first_identity = (await owner.client.get("/api/v1/auth/me")).json()["data"]["user_id"]
    _, email = fixture_user(owner)
    assert (await login(owner.client, email)).status_code == 200
    second_path, second_case = await full_set(owner, identity="SYN-ID-SHARED1")
    second = await change(
        owner.client, "POST", second_path + "/verify", {}, second_case["row_version"], uuid4().hex
    )
    assert second.status_code == 200
    data = second.json()["data"]
    assert data["case"]["status"] == "MANUAL_REVIEW"
    assert data["verification"]["reason_codes"] == ["DUPLICATE_SYNTHETIC_IDENTITY"]
    rendered = json.dumps(data)
    assert first_identity not in rendered and first_case["application_id"] not in rendered
    with owner.sessions() as session:
        assert session.scalar(select(func.count()).select_from(SyntheticIdentityClaim)) == 1


async def test_expired_claim_requires_explicit_retry_and_preserves_old_failure(
    owner: AuthAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, case = await full_set(owner)
    key = uuid4().hex
    original = ProviderRunner.run

    def interrupted(*args: Any, **kwargs: Any) -> ProviderReport:
        raise RuntimeError("Synthetic interrupted provider checkpoint")

    monkeypatch.setattr(ProviderRunner, "run", interrupted)
    stopped = await change(owner.client, "POST", path + "/verify", {}, case["row_version"], key)
    assert stopped.status_code == 500
    monkeypatch.setattr(ProviderRunner, "run", original)
    with owner.sessions() as session:
        record = session.scalars(
            select(KycVerification).where(
                KycVerification.application_id == UUID(case["application_id"])
            )
        ).one()
        record.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        session.commit()
    pending = (await owner.client.get(path + "/status")).json()["data"]
    assert pending["status"] == "SERVICE_UNAVAILABLE" and pending["capabilities"]["can_retry"]
    recovered = await change(
        owner.client, "POST", path + "/retry", {}, pending["row_version"], uuid4().hex
    )
    assert recovered.status_code == 200 and recovered.json()["data"]["case"]["status"] == "VERIFIED"
    old = await change(owner.client, "POST", path + "/verify", {}, case["row_version"], key)
    assert old.status_code == 503
    assert old.json()["data"]["verification"]["reason_codes"] == ["RECOVERY_REQUIRED"]
