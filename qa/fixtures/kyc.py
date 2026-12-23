"""Independent raw-document clients and tightly scoped operator fixture controls."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from psycopg.types.json import Jsonb

ORIGIN = "http://127.0.0.1:5173"
MEDIA_TYPES = {"pdf": "application/pdf", "png": "image/png", "jpeg": "image/jpeg"}
REQUIRED_TYPES = ("SYNTHETIC_IDENTITY", "ADDRESS_PROOF", "INCOME_PROOF")
CONTROL_SCENARIOS = frozenset(
    {
        "SUCCESS",
        "FAILED",
        "MANUAL_REVIEW",
        "HTTP_400",
        "HTTP_401",
        "HTTP_403",
        "HTTP_404",
        "HTTP_429",
        "HTTP_500",
        "HTTP_503",
        "TIMEOUT",
        "SLOW",
        "MALFORMED_JSON",
        "MISSING_FIELDS",
        "WRONG_TYPES",
        "TRANSIENT_THEN_SUCCESS",
        "PARTIAL_RESPONSE",
        "SCHEMA_CHANGE",
    }
)


def expiry(days=30):
    return (datetime.now(UTC).date() + timedelta(days=days)).isoformat()


def identity():
    return "SYN-ID-QA-" + uuid4().hex.upper()


def metadata(document_type="SYNTHETIC_IDENTITY", format="pdf", reference=None, expires=None):
    return {
        "document_type": document_type,
        "synthetic_identity_reference": reference or identity(),
        "expires_on": expires or expiry(),
        "format": format,
    }


def case_from(response):
    data = response.json()["data"]
    return data.get("case", data)


def status(client, application_id):
    reply = client.get(f"/api/v1/kyc/{application_id}/status")
    assert reply.status_code == 200
    current = case_from(reply)
    assert current["application_id"] == application_id
    assert reply.headers["ETag"] == f'"{current["row_version"]}"'
    assert reply.headers["Cache-Control"] == "no-store"
    return current


def template(client, application_id, details):
    query = {key: value for key, value in details.items() if key != "document_type"}
    reply = client.get(
        f"/api/v1/kyc/{application_id}/templates/{details['document_type']}", params=query
    )
    assert reply.status_code == 200
    assert reply.headers["Content-Type"].split(";", 1)[0] == MEDIA_TYPES[details["format"]]
    assert reply.headers["Content-Disposition"].startswith("attachment;")
    assert reply.headers["X-Content-Type-Options"] == "nosniff"
    assert reply.headers["Cache-Control"] == "no-store"
    return reply.content


def upload(
    client,
    application_id,
    details,
    content,
    *,
    version=None,
    key=None,
    filename=None,
    content_type=None,
    extra_headers=None,
):
    if version is None:
        version = status(client, application_id)["row_version"]
    csrf = client.get("/api/v1/auth/csrf").json()["data"]["csrf_token"]
    headers = {
        "Origin": ORIGIN,
        "X-CSRF-Token": csrf,
        "If-Match": f'"{version}"',
        "Idempotency-Key": key or uuid4().hex,
        "X-File-Name": filename or f"SYN-qa.{details['format']}",
        "Content-Type": content_type or MEDIA_TYPES[details["format"]],
        **(extra_headers or {}),
    }
    return client.post(
        f"/api/v1/kyc/{application_id}/documents", params=details, content=content, headers=headers
    )


def add_documents(
    client,
    application_id,
    reference=None,
    formats=("pdf", "pdf", "pdf"),
    expired_category=None,
    mismatched_category=None,
    expires=None,
):
    reference = reference or identity()
    recorded = []
    for category, format in zip(REQUIRED_TYPES, formats, strict=True):
        details = metadata(
            category,
            format,
            identity() if category == mismatched_category else reference,
            expiry(-1) if category == expired_category else expires,
        )
        content = template(client, application_id, details)
        reply = upload(client, application_id, details, content)
        assert reply.status_code == 201
        recorded.append((details, content, reply.json()["data"]["document"]))
    return recorded


def set_provider_scenario(connection, application_id, email, scenario, kind="IDENTITY", facts=None):
    """Only the live isolated owner can select a generated account's fixture."""
    if (
        kind not in {"IDENTITY", "CREDIT", "INCOME", "FRAUD"}
        or scenario not in CONTROL_SCENARIOS
        or not (email.endswith("@example.test") and email.startswith(("qa.auth.", "qa.browser.")))
    ):
        raise ValueError("Provider controls require an allowlisted synthetic fixture.")
    actual = connection.execute(
        "SELECT current_database(), current_user, host(inet_server_addr()), inet_server_port()"
    ).fetchone()
    if actual != ("loanquality_test", "loanquality_test", "127.0.0.1", 55432):
        raise ValueError("Provider fixture controls refused a non-allowlisted target.")
    owned = connection.execute(
        "SELECT l.id FROM loan_applications l JOIN applicants a ON a.id=l.applicant_id "
        "JOIN users u ON u.id=a.user_id WHERE l.id=%s AND u.email=%s",
        (application_id, email),
    ).fetchone()
    if owned is None:
        raise ValueError("Provider fixture controls require the exact generated owner/application.")
    connection.execute(
        "INSERT INTO mock_provider_controls(application_id,provider_kind,scenario,facts) "
        "VALUES (%s,%s,%s,%s) ON CONFLICT (application_id,provider_kind) "
        "DO UPDATE SET scenario=EXCLUDED.scenario,facts=EXCLUDED.facts",
        (application_id, kind, scenario, Jsonb(facts) if facts is not None else None),
    )
    connection.commit()
