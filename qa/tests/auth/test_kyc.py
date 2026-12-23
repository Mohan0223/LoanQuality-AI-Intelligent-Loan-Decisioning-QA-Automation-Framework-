"""Independent private-evidence and mock-dependency contracts over live HTTP/SQL."""

import hashlib
from uuid import uuid4

import psycopg
import pytest
from clients.api import draft, history, sign_in, verify, write
from fixtures.http import assert_status
from fixtures.http import isolated_auth_target as isolated_auth_target
from fixtures.kyc import (
    REQUIRED_TYPES,
    add_documents,
    case_from,
    expiry,
    metadata,
    set_provider_scenario,
    status,
    template,
    upload,
)

pytestmark = [pytest.mark.api, pytest.mark.database]


def test_private_templates_three_formats_encrypted_storage_and_verified_replay(
    isolated_auth_target,
    database_connection,
    runtime_connection,
):
    client = sign_in(isolated_auth_target)
    loan = draft(client)
    application_id = loan["id"]
    before = client.get(f"/api/v1/loans/{application_id}").json()["data"]
    empty = status(client, application_id)
    assert empty["row_version"] == 0 and empty["status"] == "NOT_SUBMITTED"
    assert set(empty["missing_document_types"]) == set(REQUIRED_TYPES)
    assert empty["documents"]["total"] == 0
    documents = add_documents(client, application_id, formats=("pdf", "png", "jpeg"))
    current = status(client, application_id)
    assert current["evidence_version"] == 3 and current["missing_document_types"] == []
    for _details, content, document in documents:
        assert document["sha256"] == hashlib.sha256(content).hexdigest()
        assert document["size_bytes"] == len(content) and document["is_current"]
        assert "encrypted_content" not in document
        downloaded = client.get(f"/api/v1/kyc/{application_id}/documents/{document['id']}")
        assert_status(downloaded, 200)
        assert downloaded.content == content
        assert downloaded.headers["Content-Disposition"].startswith('attachment; filename="SYN-')
        assert downloaded.headers["X-Content-Type-Options"] == "nosniff"
        encrypted = database_connection.execute(
            "SELECT encrypted_content,size_bytes,sha256 FROM kyc_documents "
            "WHERE id=%s AND application_id=%s",
            (document["id"], application_id),
        ).fetchone()
        assert encrypted is not None
        assert bytes(encrypted[0]) != content and content not in bytes(encrypted[0])
        assert encrypted[1:] == (len(content), document["sha256"])
    key = uuid4().hex
    recorded = verify(client, application_id, key=key, version=current["row_version"])
    assert_status(recorded, 200)
    payload = recorded.json()["data"]
    assert payload["case"]["status"] == "VERIFIED"
    check = payload["verification"]
    assert check["status"] == "VERIFIED" and check["attempt_count"] == 1
    assert check["provider_reference"].startswith("MOCK-")
    assert check["provider_version"] == "DEMO-PROVIDERS-1"
    assert check["correlation_id"] == recorded.headers["X-Request-ID"]
    replay = verify(client, application_id, key=key, version=current["row_version"])
    assert_status(replay, 200)
    assert replay.json()["data"] == payload
    assert replay.headers["Idempotent-Replayed"] == "true"
    assert history(client, application_id)["total"] == 1
    assert client.get(f"/api/v1/loans/{application_id}").json()["data"] == before
    listing = client.get(f"/api/v1/kyc/{application_id}/documents?page_size=2").json()["data"]
    assert listing["total"] == 3 and len(listing["items"]) == 2
    with pytest.raises(psycopg.errors.CheckViolation):
        runtime_connection.execute(
            "UPDATE kyc_verifications SET status='FAILED' WHERE id=%s", (check["id"],)
        )
    runtime_connection.rollback()


def test_upload_rejections_revision_and_cross_application_binding_leave_no_effects(
    isolated_auth_target,
):
    client = sign_in(isolated_auth_target)
    loan = draft(client)
    application_id = loan["id"]
    details = metadata()
    content = template(client, application_id, details)
    before = status(client, application_id)
    for payload, headers, expected in (
        (b"", {}, 400),
        (b"%PDF-1.4\nforged\n%%EOF\n", {}, 422),
        (content + b"\n/OpenAction /JavaScript", {}, 422),
        (b"MZ executable", {}, 415),
        (content, {"content_type": "text/html"}, 415),
        (content, {"filename": "SYN-../proof.pdf"}, 422),
        (content, {"filename": "SYN-proof.pdf:stream"}, 422),
        (content, {"filename": "SYN-proof.exe"}, 415),
    ):
        assert_status(upload(client, application_id, details, payload, **headers), expected)
    without_csrf = client.post(
        f"/api/v1/kyc/{application_id}/documents",
        params=details,
        content=content,
        headers={"Content-Type": "application/pdf", "X-File-Name": "SYN-qa.pdf"},
    )
    assert_status(without_csrf, 403)
    maximum = before["limits"]["max_file_bytes"]
    assert_status(upload(client, application_id, details, b"x" * (maximum + 1)), 413)
    assert status(client, application_id) == before
    key = uuid4().hex
    recorded = upload(client, application_id, details, content, version=0, key=key)
    assert_status(recorded, 201)
    payload = recorded.json()["data"]
    replay = upload(client, application_id, details, content, version=0, key=key)
    assert_status(replay, 201)
    assert replay.json()["data"] == payload
    assert replay.headers["Idempotent-Replayed"] == "true"
    assert_status(upload(client, application_id, details, content, version=0), 409)
    other = draft(client)
    assert_status(upload(client, other["id"], details, content), 422)
    for forged in (
        {"status": "VERIFIED"},
        {"scenario": "SUCCESS"},
        {"provider_reference": "MOCK-X"},
    ):
        assert_status(
            write(
                client,
                "POST",
                f"/api/v1/kyc/{application_id}/verify",
                forged,
                payload["case"]["row_version"],
                uuid4().hex,
            ),
            422,
        )
    assert_status(client.get(f"/api/v1/kyc/{application_id}/documents?page_size=101"), 422)
    assert_status(client.get(f"/api/v1/kyc/{application_id}/verifications?page=0"), 422)
    assert status(client, application_id)["evidence_version"] == 1


def test_missing_expired_and_mismatched_identity_are_business_facts_not_provider_failures(
    isolated_auth_target,
):
    client = sign_in(isolated_auth_target)
    missing_id = draft(client)["id"]
    missing = verify(client, missing_id)
    assert_status(missing, 200)
    assert missing.json()["data"]["verification"]["reason_codes"] == ["MISSING_DOCUMENTS"]
    assert case_from(missing)["status"] == "MANUAL_REVIEW"
    assert missing.json()["data"]["verification"]["attempt_count"] == 0
    expired_id = draft(client)["id"]
    expired = add_documents(client, expired_id, expired_category="SYNTHETIC_IDENTITY")
    rejected = verify(client, expired_id)
    assert_status(rejected, 200)
    assert rejected.json()["data"]["verification"]["status"] == "EXPIRED"
    assert rejected.json()["data"]["verification"]["attempt_count"] == 0
    expired_document = expired[0][2]
    assert_status(client.get(f"/api/v1/kyc/{expired_id}/documents/{expired_document['id']}"), 410)
    mismatch_id = draft(client)["id"]
    add_documents(client, mismatch_id, mismatched_category="INCOME_PROOF")
    mismatch = verify(client, mismatch_id)
    assert_status(mismatch, 200)
    check = mismatch.json()["data"]["verification"]
    assert check["status"] == "FAILED" and check["attempt_count"] == 0
    assert check["reason_codes"] == ["DOCUMENT_IDENTITY_MISMATCH"]
    assert all("FRAUD" not in reason for reason in check["reason_codes"])
    today_id = draft(client)["id"]
    today_docs = add_documents(client, today_id, expires=expiry(0))
    today = verify(client, today_id)
    assert_status(today, 200)
    assert case_from(today)["status"] == "VERIFIED"
    assert_status(client.get(f"/api/v1/kyc/{today_id}/documents/{today_docs[0][2]['id']}"), 200)


@pytest.mark.parametrize(
    ("scenario", "attempts"),
    [
        ("TIMEOUT", 3),
        ("HTTP_400", 1),
        ("HTTP_401", 1),
        ("HTTP_403", 1),
        ("HTTP_404", 1),
        ("HTTP_429", 3),
        ("HTTP_500", 3),
        ("HTTP_503", 3),
        ("MALFORMED_JSON", 1),
        ("MISSING_FIELDS", 1),
        ("WRONG_TYPES", 1),
        ("PARTIAL_RESPONSE", 1),
        ("SCHEMA_CHANGE", 1),
    ],
)
def test_provider_failures_are_durable_unavailable_and_replay_does_not_retry(
    isolated_auth_target,
    database_connection,
    scenario,
    attempts,
):
    client = sign_in(isolated_auth_target)
    application_id = draft(client)["id"]
    add_documents(client, application_id)
    set_provider_scenario(database_connection, application_id, isolated_auth_target[1], scenario)
    revision = status(client, application_id)["row_version"]
    key = uuid4().hex
    failed = verify(client, application_id, key=key, version=revision)
    assert_status(failed, 503)
    payload = failed.json()["data"]
    assert failed.json()["error"]["code"] == "kyc_provider_unavailable"
    assert payload["case"]["status"] == "SERVICE_UNAVAILABLE"
    check = payload["verification"]
    assert check["status"] == "SERVICE_UNAVAILABLE" and check["attempt_count"] == attempts
    assert len(check["attempts"]) == attempts
    assert [item["number"] for item in check["attempts"]] == list(range(1, attempts + 1))
    assert all(item["correlation_id"] == check["correlation_id"] for item in check["attempts"])
    assert check["provider_reference"] is None
    replay = verify(client, application_id, key=key, version=revision)
    assert_status(replay, 503)
    assert replay.json()["data"] == payload and replay.headers["Idempotent-Replayed"] == "true"
    assert history(client, application_id)["total"] == 1
    loan = client.get(f"/api/v1/loans/{application_id}").json()["data"]
    assert loan["status"] == "DRAFT" and loan["assessment_available"] is False


@pytest.mark.parametrize(
    ("scenario", "expected", "attempts"),
    [
        ("FAILED", "FAILED", 1),
        ("MANUAL_REVIEW", "MANUAL_REVIEW", 1),
        ("TRANSIENT_THEN_SUCCESS", "VERIFIED", 2),
    ],
)
def test_controlled_business_outcomes_and_eligible_transient_recovery(
    isolated_auth_target,
    database_connection,
    scenario,
    expected,
    attempts,
):
    client = sign_in(isolated_auth_target)
    application_id = draft(client)["id"]
    add_documents(client, application_id)
    set_provider_scenario(database_connection, application_id, isolated_auth_target[1], scenario)
    reply = verify(client, application_id)
    assert_status(reply, 200)
    check = reply.json()["data"]["verification"]
    assert check["status"] == expected and check["attempt_count"] == attempts
    assert check["provider_reference"].startswith("MOCK-")


def test_operator_recovery_requires_new_retry_key_and_preserves_failed_response(
    isolated_auth_target,
    database_connection,
):
    client = sign_in(isolated_auth_target)
    application_id = draft(client)["id"]
    add_documents(client, application_id)
    set_provider_scenario(database_connection, application_id, isolated_auth_target[1], "HTTP_503")
    old_version = status(client, application_id)["row_version"]
    old_key = uuid4().hex
    failed = verify(client, application_id, key=old_key, version=old_version)
    assert_status(failed, 503)
    original = failed.json()["data"]
    set_provider_scenario(database_connection, application_id, isolated_auth_target[1], "SUCCESS")
    recovered = verify(client, application_id, retry=True)
    assert_status(recovered, 200)
    assert case_from(recovered)["status"] == "VERIFIED"
    replay = verify(client, application_id, key=old_key, version=old_version)
    assert_status(replay, 503)
    assert replay.json()["data"] == original
    records = history(client, application_id)
    assert records["total"] == 2
    assert [item["status"] for item in records["items"]] == ["VERIFIED", "SERVICE_UNAVAILABLE"]
    assert [item["attempt_count"] for item in records["items"]] == [1, 3]


def test_runtime_cannot_rewrite_private_content_attempts_claims_or_controls(runtime_connection):
    statements = (
        "UPDATE kyc_documents SET sha256=sha256 WHERE false",
        "DELETE FROM kyc_documents WHERE false",
        "UPDATE kyc_provider_attempts SET code=code WHERE false",
        "DELETE FROM kyc_provider_attempts WHERE false",
        "UPDATE synthetic_identity_claims SET identity_reference=identity_reference WHERE false",
        "DELETE FROM synthetic_identity_claims WHERE false",
        "UPDATE mock_provider_controls SET scenario=scenario WHERE false",
        "DELETE FROM mock_provider_controls WHERE false",
        "DELETE FROM kyc_verifications WHERE false",
    )
    for statement in statements:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            runtime_connection.execute(statement)
        runtime_connection.rollback()
