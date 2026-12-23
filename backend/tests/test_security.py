"""Cryptographic boundary checks using temporary keys and synthetic credentials."""

import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import jwt
import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr, ValidationError

from app.core.auth_config import AuthSettings
from app.core.security import Security


@pytest.fixture(scope="module")
def configuration() -> AuthSettings:
    return AuthSettings(
        _env_file=None,
        jwt_secret=SecretStr(secrets.token_urlsafe(64)),
        mail_encryption_key=SecretStr(Fernet.generate_key().decode("ascii")),
    )


@pytest.fixture(scope="module")
def security(configuration: AuthSettings) -> Security:
    return Security(configuration)


def test_password_hashes_are_salted_argon2id_and_reject_other_passwords(security: Security) -> None:
    password = secrets.token_urlsafe(24)
    first, second = security.hash_password(password), security.hash_password(password)
    assert first != second
    assert first.startswith("$argon2id$v=19$m=19456,t=2,p=1$")
    assert security.verify_password(password, first)
    assert security.verify_password(password, second)
    assert not security.verify_password(password + "x", first)
    assert not security.verify_password(password, "invalid-hash")
    assert not security.needs_rehash(first)


def test_access_token_round_trip_contains_explicit_identity_and_session(security: Security) -> None:
    user, session = uuid4(), uuid4()
    claims = security.decode_access_token(security.create_access_token(user, session, 7))
    assert claims["sub"] == str(user)
    assert claims["sid"] == str(session)
    assert claims["sv"] == 7
    assert claims["type"] == "access"


@pytest.mark.parametrize(
    "mutation",
    [
        "expired",
        "wrong_issuer",
        "wrong_audience",
        "audience_array",
        "future_issued",
        "future_not_before",
        "missing_session",
        "missing_jti",
        "invalid_user",
        "invalid_session",
        "wrong_purpose",
        "string_version",
        "boolean_version",
        "zero_version",
        "string_expiry",
        "wrong_algorithm",
        "wrong_signature",
        "unsigned",
    ],
)
def test_access_credentials_fail_closed(
    mutation: str, security: Security, configuration: AuthSettings
) -> None:
    valid = security.create_access_token(uuid4(), uuid4(), 1)
    claims: dict[str, Any] = jwt.decode(valid, options={"verify_signature": False})
    now = int(datetime.now(UTC).timestamp())
    changes: dict[str, tuple[str, object]] = {
        "expired": ("exp", now - 1),
        "wrong_issuer": ("iss", "untrusted-issuer"),
        "wrong_audience": ("aud", "another-client"),
        "audience_array": ("aud", [configuration.jwt_audience]),
        "future_issued": ("iat", now + 3600),
        "future_not_before": ("nbf", now + 3600),
        "invalid_user": ("sub", "invalid-uuid"),
        "invalid_session": ("sid", "invalid-uuid"),
        "wrong_purpose": ("type", "csrf"),
        "string_version": ("sv", "1"),
        "boolean_version": ("sv", True),
        "zero_version": ("sv", 0),
        "string_expiry": ("exp", str(now + 900)),
    }
    if mutation in changes:
        field, value = changes[mutation]
        claims[field] = value
    elif mutation == "missing_session":
        del claims["sid"]
    elif mutation == "missing_jti":
        del claims["jti"]
    key = configuration.jwt_secret.get_secret_value()
    algorithm = "HS256"
    if mutation == "wrong_algorithm":
        algorithm = "HS384"
    if mutation == "wrong_signature":
        key = secrets.token_urlsafe(64)
    if mutation == "unsigned":
        key, algorithm = "", "none"
    credential = jwt.encode(claims, key, algorithm=algorithm)
    with pytest.raises(ValueError, match="^Invalid credential\\.$"):
        security.decode_access_token(credential)


def test_csrf_signature_binds_nonce_and_session_and_has_separate_audience(
    security: Security,
) -> None:
    session, nonce = uuid4(), security.new_secret(32)
    csrf = security.create_csrf_cookie(nonce, session)
    assert security.decode_csrf_cookie(csrf) == (nonce, session)
    assert security.decode_csrf_cookie(security.create_csrf_cookie(nonce)) == (nonce, None)
    with pytest.raises(ValueError):
        security.decode_access_token(csrf)
    with pytest.raises(ValueError):
        security.decode_csrf_cookie(security.create_access_token(uuid4(), session, 1))
    with pytest.raises(ValueError):
        security.create_csrf_cookie("malformed")


def test_encrypted_notification_payload_is_randomized_and_authenticated(security: Security) -> None:
    payload = {
        "token": secrets.token_urlsafe(48),
        "purpose": "VERIFY_EMAIL",
        "expires_at": (datetime.now(UTC) + timedelta(minutes=60)).isoformat(),
    }
    first, second = security.encrypt_payload(payload), security.encrypt_payload(payload)
    assert first != second
    assert payload["token"] not in first
    assert security.decrypt_payload(first) == payload
    assert security.decrypt_payload(second) == payload
    altered = first[:40] + ("A" if first[40] != "A" else "B") + first[41:]
    with pytest.raises(ValueError, match="^Invalid notification payload\\.$"):
        security.decrypt_payload(altered)


@pytest.mark.parametrize("invalid_field", ["jwt_secret", "mail_encryption_key"])
def test_authentication_configuration_rejects_weak_or_invalid_keys(invalid_field: str) -> None:
    values = {
        "jwt_secret": SecretStr(secrets.token_urlsafe(64)),
        "mail_encryption_key": SecretStr(Fernet.generate_key().decode("ascii")),
    }
    weak = "synthetic-invalid-key"
    values[invalid_field] = SecretStr(weak)
    with pytest.raises(ValidationError) as rejected:
        AuthSettings(
            _env_file=None,
            jwt_secret=values["jwt_secret"],
            mail_encryption_key=values["mail_encryption_key"],
        )
    assert weak not in str(rejected.value)
