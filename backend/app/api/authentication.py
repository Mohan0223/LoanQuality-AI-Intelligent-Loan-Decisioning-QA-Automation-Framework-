"""Cookie authentication, explicit transaction boundaries, and scoped account APIs."""

import secrets
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal, TypeVar
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from starlette.responses import Response

from app.api.dependencies import (
    ACCESS_COOKIE,
    CSRF_COOKIE,
    REFRESH_COOKIE,
    AuthDependencies,
    SessionFactory,
    create_auth_dependencies,
)
from app.core.auth_config import AuthSettings
from app.core.security import Security
from app.models import RefreshToken, SessionFamily, User
from app.schemas.auth import (
    ChangePasswordRequest,
    EmailRequest,
    LoginRequest,
    ProfileUpdate,
    RegisterRequest,
    ResetPasswordRequest,
    TokenRequest,
    UserResponse,
    UserRolesUpdate,
    UserStatusUpdate,
)
from app.services.authentication import AuthError, AuthService, Principal, SessionTokens
from app.services.mailbox import MailDispatcher

T = TypeVar("T")


def principal_data(principal: Principal) -> dict[str, object]:
    return {
        "user_id": str(principal.user_id),
        "email": principal.email,
        "full_name": principal.full_name,
        "roles": list(principal.roles),
        "permissions": sorted(principal.permissions),
    }


def authentication_router(
    sessions: SessionFactory,
    settings: AuthSettings,
    security: Security,
    dispatcher: MailDispatcher,
    trusted_origins: set[str],
    dependencies: AuthDependencies | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["accounts"])
    account = dependencies or create_auth_dependencies(
        sessions, settings, security, trusted_origins
    )
    get_service = account.get_service
    csrf_guard = account.csrf_guard
    current_principal = account.current_principal
    bound_principal = account.bound_principal
    cookie_samesite: Literal["lax", "none"] = "none" if settings.cookie_secure else "lax"

    def perform(service: AuthService, operation: Callable[[], T]) -> T:
        try:
            result = operation()
        except AuthError as error:
            if error.persist_changes:
                service.session.commit()
            else:
                service.session.rollback()
            raise
        service.session.commit()
        # Outbox delivery starts only after the account/token transaction committed.
        for notification_id in service.notification_ids:
            dispatcher.send(notification_id)
        return result

    def response(request: Request, data: object, status: int = 200) -> JSONResponse:
        return JSONResponse(
            status_code=status, content={"data": data, "request_id": request.state.request_id}
        )

    def user_data(service: AuthService, user: User) -> dict[str, object]:
        data = UserResponse.model_validate(user).model_copy(
            update={"roles": service.roles_for_user(user.id)}
        )
        return data.model_dump(mode="json")

    def set_csrf_cookie(result: Response, token: str) -> None:
        result.set_cookie(
            CSRF_COOKIE,
            token,
            max_age=settings.refresh_token_expire_days * 86400,
            path="/api/v1",
            secure=settings.cookie_secure,
            httponly=False,
            samesite=cookie_samesite,
        )

    def token_response(request: Request, tokens: SessionTokens) -> JSONResponse:
        result = response(
            request,
            {"user": principal_data(tokens.principal), "csrf_token": tokens.csrf_cookie},
        )
        result.set_cookie(
            ACCESS_COOKIE,
            tokens.access_token,
            max_age=settings.access_token_expire_minutes * 60,
            path="/api/v1",
            secure=settings.cookie_secure,
            httponly=True,
            samesite=cookie_samesite,
        )
        result.set_cookie(
            REFRESH_COOKIE,
            tokens.refresh_token,
            max_age=settings.refresh_token_expire_days * 86400,
            path="/api/v1/auth",
            secure=settings.cookie_secure,
            httponly=True,
            samesite=cookie_samesite,
        )
        set_csrf_cookie(result, tokens.csrf_cookie)
        return result

    def cleared_response() -> Response:
        result = Response(status_code=204)
        for name, path, http_only in (
            (ACCESS_COOKIE, "/api/v1", True),
            (REFRESH_COOKIE, "/api/v1/auth", True),
            (CSRF_COOKIE, "/api/v1", False),
        ):
            result.delete_cookie(
                name,
                path=path,
                secure=settings.cookie_secure,
                httponly=http_only,
                samesite=cookie_samesite,
            )
        return result

    def client_ip(request: Request) -> str:
        # Do not trust caller-supplied forwarding headers on this direct local server.
        return request.client.host if request.client else "local"

    def refresh_family(service: AuthService, request: Request) -> SessionFamily | None:
        raw = request.cookies.get(REFRESH_COOKIE, "")
        if not raw:
            return None
        return service.session.scalar(
            select(SessionFamily)
            .join(RefreshToken, RefreshToken.token_family_id == SessionFamily.id)
            .where(
                RefreshToken.token_hash == security.digest(raw),
                RefreshToken.consumed_at.is_(None),
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > datetime.now(UTC),
                SessionFamily.revoked_at.is_(None),
                SessionFamily.expires_at > datetime.now(UTC),
            )
        )

    @router.get("/auth/csrf")
    def get_csrf(request: Request, service: AuthService = Depends(get_service)) -> JSONResponse:
        origin = request.headers.get("Origin")
        if origin is not None and origin not in trusted_origins:
            raise AuthError(403, "csrf_rejected", "The request could not be verified.")
        family = refresh_family(service, request)
        try:
            principal = service.authenticate(request.cookies.get(ACCESS_COOKIE, ""))
            family = service.session.get(SessionFamily, principal.sid)
        except AuthError:
            pass
        cookie = request.cookies.get(CSRF_COOKIE, "")
        try:
            nonce, sid = security.decode_csrf_cookie(cookie)
            reusable = (family is None and sid is None) or (
                family is not None
                and sid == family.id
                and secrets.compare_digest(family.csrf_token_hash, security.digest(nonce))
            )
        except ValueError:
            reusable = False
        if not reusable:
            nonce = security.new_secret(32)
            # Missing session-bound CSRF cannot be reconstructed from its digest.
            # A pre-login token permits signing in again without changing a live family on GET.
            cookie = security.create_csrf_cookie(nonce)
        result = response(
            request,
            {
                "csrf_token": cookie,
                "requires_reauthentication": family is not None and not reusable,
            },
        )
        set_csrf_cookie(result, cookie)
        return result

    @router.post("/auth/register", dependencies=[Depends(csrf_guard)], status_code=201)
    def register(
        body: RegisterRequest, request: Request, service: AuthService = Depends(get_service)
    ) -> JSONResponse:
        user = perform(
            service,
            lambda: service.register(
                body.email,
                body.full_name,
                body.password.get_secret_value(),
                body.accepted_privacy_terms,
                client_ip(request),
                request.state.request_id,
            ),
        )
        return response(request, {"user": user_data(service, user)}, 201)

    @router.post("/auth/verify-email", dependencies=[Depends(csrf_guard)])
    def verify_email(
        body: TokenRequest, request: Request, service: AuthService = Depends(get_service)
    ) -> JSONResponse:
        perform(
            service,
            lambda: service.verify_email(
                body.token.get_secret_value(), client_ip(request), request.state.request_id
            ),
        )
        return response(request, {"message": "Email verified. You can sign in."})

    @router.post("/auth/resend-verification", dependencies=[Depends(csrf_guard)])
    def resend_verification(
        body: EmailRequest, request: Request, service: AuthService = Depends(get_service)
    ) -> JSONResponse:
        perform(
            service,
            lambda: service.resend_verification(
                body.email, client_ip(request), request.state.request_id
            ),
        )
        return response(request, {"message": "If eligible, an email will be delivered."})

    @router.post("/auth/forgot-password", dependencies=[Depends(csrf_guard)])
    def forgot_password(
        body: EmailRequest, request: Request, service: AuthService = Depends(get_service)
    ) -> JSONResponse:
        perform(
            service,
            lambda: service.forgot_password(
                body.email, client_ip(request), request.state.request_id
            ),
        )
        return response(request, {"message": "If eligible, an email will be delivered."})

    @router.post("/auth/login", dependencies=[Depends(csrf_guard)])
    def login(
        body: LoginRequest, request: Request, service: AuthService = Depends(get_service)
    ) -> JSONResponse:
        tokens = perform(
            service,
            lambda: service.login(
                body.email,
                body.password.get_secret_value(),
                client_ip(request),
                request.state.request_id,
            ),
        )
        return token_response(request, tokens)

    @router.post("/auth/refresh")
    def refresh(
        request: Request,
        csrf: tuple[str, UUID | None] = Depends(csrf_guard),
        service: AuthService = Depends(get_service),
    ) -> JSONResponse:
        tokens = perform(
            service,
            lambda: service.refresh(
                request.cookies.get(REFRESH_COOKIE, ""),
                csrf[0],
                client_ip(request),
                request.state.request_id,
            ),
        )
        return token_response(request, tokens)

    @router.post("/auth/logout", status_code=204)
    def logout(
        request: Request,
        csrf: tuple[str, UUID | None] = Depends(csrf_guard),
        service: AuthService = Depends(get_service),
    ) -> Response:
        try:
            principal: Principal | None = service.authenticate(
                request.cookies.get(ACCESS_COOKIE, "")
            )
        except AuthError:
            principal = None
        family = (
            service.session.get(SessionFamily, principal.sid)
            if principal
            else refresh_family(service, request)
        )
        if family is not None and (
            csrf[1] != family.id
            or not secrets.compare_digest(family.csrf_token_hash, security.digest(csrf[0]))
        ):
            raise AuthError(403, "csrf_rejected", "The request could not be verified.")
        perform(
            service,
            lambda: service.logout(
                principal, request.state.request_id, request.cookies.get(REFRESH_COOKIE)
            ),
        )
        return cleared_response()

    @router.post("/auth/reset-password", dependencies=[Depends(csrf_guard)], status_code=204)
    def reset_password(
        body: ResetPasswordRequest, request: Request, service: AuthService = Depends(get_service)
    ) -> Response:
        perform(
            service,
            lambda: service.reset_password(
                body.token.get_secret_value(),
                body.new_password.get_secret_value(),
                client_ip(request),
                request.state.request_id,
            ),
        )
        return cleared_response()

    @router.patch("/auth/password", status_code=204)
    def change_password(
        body: ChangePasswordRequest,
        request: Request,
        principal: Principal = Depends(bound_principal),
        service: AuthService = Depends(get_service),
    ) -> Response:
        perform(
            service,
            lambda: service.change_password(
                principal,
                body.current_password.get_secret_value(),
                body.new_password.get_secret_value(),
                request.state.request_id,
            ),
        )
        return cleared_response()

    @router.get("/auth/me")
    def me(request: Request, principal: Principal = Depends(current_principal)) -> JSONResponse:
        return response(request, principal_data(principal))

    @router.get("/users")
    def list_users(
        request: Request,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
        principal: Principal = Depends(current_principal),
        service: AuthService = Depends(get_service),
    ) -> JSONResponse:
        users = service.list_users(principal, page, page_size)
        return response(
            request,
            {
                "items": [user_data(service, user) for user in users.users],
                "total": users.total,
                "page": users.page,
                "page_size": users.page_size,
            },
        )

    @router.get("/users/{user_id}")
    def get_user(
        user_id: UUID,
        request: Request,
        principal: Principal = Depends(current_principal),
        service: AuthService = Depends(get_service),
    ) -> JSONResponse:
        return response(request, user_data(service, service.get_user(principal, user_id)))

    @router.patch("/users/{user_id}")
    def update_profile(
        user_id: UUID,
        body: ProfileUpdate,
        request: Request,
        principal: Principal = Depends(bound_principal),
        service: AuthService = Depends(get_service),
    ) -> JSONResponse:
        if user_id != principal.user_id:
            raise AuthError(404, "not_found", "The account was not found.")
        user = perform(
            service,
            lambda: service.update_profile(principal, body.full_name, request.state.request_id),
        )
        return response(request, user_data(service, user))

    @router.patch("/users/{user_id}/status")
    def set_status(
        user_id: UUID,
        body: UserStatusUpdate,
        request: Request,
        principal: Principal = Depends(bound_principal),
        service: AuthService = Depends(get_service),
    ) -> JSONResponse:
        user = perform(
            service,
            lambda: service.set_status(
                principal, user_id, body.is_active, request.state.request_id
            ),
        )
        return response(request, user_data(service, user))

    @router.put("/users/{user_id}/roles")
    def set_roles(
        user_id: UUID,
        body: UserRolesUpdate,
        request: Request,
        principal: Principal = Depends(bound_principal),
        service: AuthService = Depends(get_service),
    ) -> JSONResponse:
        user = perform(
            service,
            lambda: service.set_roles(
                principal, user_id, list(body.roles), request.state.request_id
            ),
        )
        return response(request, user_data(service, user))

    return router
