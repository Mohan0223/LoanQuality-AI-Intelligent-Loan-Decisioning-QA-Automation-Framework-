"""Shared database-authoritative account and CSRF dependencies for protected APIs."""

import secrets
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.auth_config import AuthSettings
from app.core.security import Security
from app.models import SessionFamily
from app.services.authentication import AuthError, AuthService, Principal

SessionFactory = Callable[[], Session]
ACCESS_COOKIE = "lqa_access"
REFRESH_COOKIE = "lqa_refresh"
CSRF_COOKIE = "lqa_csrf"


@dataclass(frozen=True)
class AuthDependencies:
    get_service: Callable[[], Iterator[AuthService]]
    csrf_guard: Callable[[Request], tuple[str, UUID | None]]
    current_principal: Callable[..., Principal]
    bound_principal: Callable[..., Principal]


def create_auth_dependencies(
    sessions: SessionFactory,
    settings: AuthSettings,
    security: Security,
    trusted_origins: set[str],
) -> AuthDependencies:
    def get_service() -> Iterator[AuthService]:
        with sessions() as session:
            yield AuthService(session, settings, security)

    def csrf_guard(request: Request) -> tuple[str, UUID | None]:
        cookie = request.cookies.get(CSRF_COOKIE, "")
        header = request.headers.get("X-CSRF-Token", "")
        if (
            request.headers.get("Origin") not in trusted_origins
            or not cookie
            or not secrets.compare_digest(cookie.encode("utf-8"), header.encode("utf-8"))
        ):
            raise AuthError(403, "csrf_rejected", "The request could not be verified.")
        try:
            return security.decode_csrf_cookie(cookie)
        except ValueError:
            raise AuthError(403, "csrf_rejected", "The request could not be verified.") from None

    def current_principal(
        request: Request, service: AuthService = Depends(get_service)
    ) -> Principal:
        return service.authenticate(request.cookies.get(ACCESS_COOKIE, ""))

    def bound_principal(
        service: AuthService = Depends(get_service),
        principal: Principal = Depends(current_principal),
        csrf: tuple[str, UUID | None] = Depends(csrf_guard),
    ) -> Principal:
        nonce, sid = csrf
        family = service.session.get(SessionFamily, principal.sid)
        if (
            sid != principal.sid
            or family is None
            or not secrets.compare_digest(family.csrf_token_hash, security.digest(nonce))
        ):
            raise AuthError(403, "csrf_rejected", "The request could not be verified.")
        return principal

    return AuthDependencies(get_service, csrf_guard, current_principal, bound_principal)
