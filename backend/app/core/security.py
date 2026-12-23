"""Small cryptographic primitives; database facts remain authoritative."""

import hashlib
import hmac
import json
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from argon2.low_level import Type
from cryptography.fernet import Fernet, InvalidToken

from app.core.auth_config import AuthSettings


class Security:
    """Use separated token purposes and fixed algorithms with redacted failures."""

    def __init__(self, settings: AuthSettings) -> None:
        self.settings = settings
        self._jwt_key = settings.jwt_secret.get_secret_value()
        self._fernet = Fernet(settings.mail_encryption_key.get_secret_value().encode("ascii"))
        self._hasher = PasswordHasher(
            time_cost=2, memory_cost=19456, parallelism=1, hash_len=32, salt_len=16, type=Type.ID
        )
        self._dummy_hash = self._hasher.hash(secrets.token_urlsafe(32))

    def hash_password(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify_password(self, password: str, encoded: str) -> bool:
        try:
            return self._hasher.verify(encoded, password)
        except (VerificationError, InvalidHashError):
            return False

    def needs_rehash(self, encoded: str) -> bool:
        try:
            return self._hasher.check_needs_rehash(encoded)
        except InvalidHashError:
            return True

    def dummy_verify(self, password: str) -> None:
        self.verify_password(password, self._dummy_hash)

    @staticmethod
    def new_secret(nbytes: int = 48) -> str:
        return secrets.token_urlsafe(nbytes)

    @staticmethod
    def digest(raw: str) -> str:
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def rate_bucket(self, action: str, email_or_ip: str) -> str:
        value = f"rate-limit\x00{action}\x00{email_or_ip}".encode()
        return hmac.new(self._jwt_key.encode(), value, hashlib.sha256).hexdigest()

    def create_access_token(self, user_id: UUID, sid: UUID, security_version: int) -> str:
        now = datetime.now(UTC)
        return jwt.encode(
            {
                "iss": self.settings.jwt_issuer,
                "aud": self.settings.jwt_audience,
                "sub": str(user_id),
                "sid": str(sid),
                "sv": security_version,
                "jti": str(uuid4()),
                "type": "access",
                "iat": now,
                "nbf": now,
                "exp": now + timedelta(minutes=self.settings.access_token_expire_minutes),
            },
            self._jwt_key,
            algorithm="HS256",
        )

    def _decode(self, raw: str, audience: str, required: list[str]) -> dict[str, Any]:
        try:
            claims = jwt.decode(
                raw,
                self._jwt_key,
                algorithms=["HS256"],
                issuer=self.settings.jwt_issuer,
                audience=audience,
                options={"require": required, "strict_aud": True},
            )
            for field in ("exp", "iat", "nbf"):
                if type(claims[field]) is not int:
                    raise ValueError
            UUID(claims["jti"])
            return claims
        except (jwt.PyJWTError, ValueError, TypeError, KeyError, AttributeError):
            raise ValueError("Invalid credential.") from None

    def decode_access_token(self, raw: str) -> dict[str, Any]:
        claims = self._decode(
            raw,
            self.settings.jwt_audience,
            ["iss", "aud", "exp", "iat", "nbf", "sub", "sid", "sv", "jti", "type"],
        )
        try:
            UUID(claims["sub"])
            UUID(claims["sid"])
            if claims["type"] != "access" or type(claims["sv"]) is not int or claims["sv"] < 1:
                raise ValueError
        except (ValueError, TypeError, KeyError, AttributeError):
            raise ValueError("Invalid credential.") from None
        return claims

    def create_csrf_cookie(self, nonce: str, sid: UUID | None = None) -> str:
        if re.fullmatch(r"[A-Za-z0-9_-]{43}", nonce) is None:
            raise ValueError("Invalid CSRF nonce.")
        now = datetime.now(UTC)
        return jwt.encode(
            {
                "iss": self.settings.jwt_issuer,
                "aud": f"{self.settings.jwt_audience}:csrf",
                "type": "csrf",
                "nonce": nonce,
                "sid": str(sid) if sid else None,
                "jti": str(uuid4()),
                "iat": now,
                "nbf": now,
                "exp": now + timedelta(days=self.settings.refresh_token_expire_days),
            },
            self._jwt_key,
            algorithm="HS256",
        )

    def decode_csrf_cookie(self, cookie: str) -> tuple[str, UUID | None]:
        claims = self._decode(
            cookie,
            f"{self.settings.jwt_audience}:csrf",
            ["iss", "aud", "exp", "iat", "nbf", "jti", "type", "nonce"],
        )
        try:
            nonce = claims["nonce"]
            if claims["type"] != "csrf" or not isinstance(nonce, str):
                raise ValueError
            if re.fullmatch(r"[A-Za-z0-9_-]{43}", nonce) is None:
                raise ValueError
            sid = UUID(claims["sid"]) if claims.get("sid") is not None else None
            return nonce, sid
        except (ValueError, TypeError, KeyError, AttributeError):
            raise ValueError("Invalid CSRF credential.") from None

    def encrypt_payload(self, payload: dict[str, str]) -> str:
        raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        return self._fernet.encrypt(raw).decode("ascii")

    def decrypt_payload(self, encrypted: str) -> dict[str, str]:
        try:
            raw = self._fernet.decrypt(encrypted.encode("ascii"))
            payload: object = json.loads(raw)
            if not isinstance(payload, dict) or any(
                not isinstance(key, str) or not isinstance(value, str)
                for key, value in payload.items()
            ):
                raise ValueError
            return payload
        except (InvalidToken, ValueError, UnicodeError, TypeError):
            raise ValueError("Invalid notification payload.") from None
