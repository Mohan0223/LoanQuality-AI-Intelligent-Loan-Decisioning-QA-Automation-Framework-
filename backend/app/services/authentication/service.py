"""Database-authoritative authentication and account administration.

The service never commits. A caller must commit successful calls and AuthError failures
whose persist_changes flag is true, so counters, audit events, and replay revocations survive.
Every credential mutation takes the account row lock before session/token row locks.
"""

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import case, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.auth_config import AuthSettings
from app.core.security import Security
from app.models import (
    AccountToken,
    AuditLog,
    AuthRateLimit,
    Notification,
    Permission,
    RefreshToken,
    Role,
    RolePermission,
    SessionFamily,
    User,
    UserRole,
)


class AuthError(Exception):
    """Fixed public errors carrying an explicit transaction disposition."""

    def __init__(
        self, status_code: int, code: str, message: str, *, persist_changes: bool = False
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.persist_changes = persist_changes


@dataclass(frozen=True)
class Principal:
    user_id: UUID
    sid: UUID
    email: str
    full_name: str
    roles: tuple[str, ...]
    permissions: frozenset[str]


@dataclass(frozen=True)
class SessionTokens:
    access_token: str
    refresh_token: str
    csrf_nonce: str
    csrf_cookie: str
    principal: Principal


@dataclass(frozen=True)
class UserPage:
    users: list[User]
    total: int
    page: int
    page_size: int


class AuthService:
    """Use one short-lived SQLAlchemy transaction per request."""

    def __init__(self, session: Session, settings: AuthSettings, security: Security) -> None:
        self.session = session
        self.settings = settings
        self.security = security
        self.notification_ids: list[UUID] = []

    @staticmethod
    def _now() -> datetime:
        return datetime.now(UTC)

    @staticmethod
    def _unauthenticated() -> AuthError:
        return AuthError(401, "unauthenticated", "Authentication is required.")

    def _audit(
        self,
        event: str,
        request_id: str,
        *,
        actor_id: UUID | None = None,
        target_id: UUID | None = None,
        target_type: str = "user",
        details: dict[str, object] | None = None,
    ) -> None:
        self.session.add(
            AuditLog(
                actor_id=actor_id,
                event_name=event,
                target_type=target_type,
                target_id=target_id,
                request_id=request_id[:64] or "local",
                details=details or {},
            )
        )

    def _rate(self, action: str, identity: str, ip: str, request_id: str) -> None:
        """One PostgreSQL upsert serializes each process-independent rate bucket."""
        now = self._now()
        expiry = now + timedelta(seconds=self.settings.rate_window_seconds)
        buckets = [(f"{action}:identity", identity, self.settings.login_limit)]
        if ip:
            buckets.append((f"{action}:ip", ip, self.settings.ip_limit))
        exceeded = False
        for name, value, limit in buckets:
            key = self.security.rate_bucket(name, value)
            counter = insert(AuthRateLimit).values(
                bucket_key=key, attempt_count=1, window_expires_at=expiry, updated_at=now
            )
            statement = counter.on_conflict_do_update(
                index_elements=[AuthRateLimit.bucket_key],
                set_={
                    "attempt_count": case(
                        (AuthRateLimit.window_expires_at <= now, 1),
                        else_=AuthRateLimit.attempt_count + 1,
                    ),
                    "window_expires_at": case(
                        (AuthRateLimit.window_expires_at <= now, expiry),
                        else_=AuthRateLimit.window_expires_at,
                    ),
                    "updated_at": now,
                },
            ).returning(AuthRateLimit.attempt_count)
            count = self.session.scalar(statement)
            exceeded = exceeded or count is None or count > limit
        if exceeded:
            self._audit("auth.rate_limited", request_id, details={"action": action})
            raise AuthError(
                429, "rate_limited", "Too many attempts. Try again later.", persist_changes=True
            )

    def _locked_user(self, user_id: UUID) -> User | None:
        return self.session.scalar(
            select(User)
            .where(User.id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    def roles_for_user(self, user_id: UUID) -> tuple[str, ...]:
        return tuple(
            self.session.scalars(
                select(Role.code)
                .join(UserRole, UserRole.role_id == Role.id)
                .where(UserRole.user_id == user_id)
                .order_by(Role.code)
            )
        )

    def _principal(self, user: User, sid: UUID) -> Principal:
        permissions = frozenset(
            self.session.scalars(
                select(Permission.code)
                .join(RolePermission, RolePermission.permission_id == Permission.id)
                .join(UserRole, UserRole.role_id == RolePermission.role_id)
                .where(UserRole.user_id == user.id)
                .distinct()
            )
        )
        return Principal(
            user_id=user.id,
            sid=sid,
            email=user.email,
            full_name=user.full_name,
            roles=self.roles_for_user(user.id),
            permissions=permissions,
        )

    def _session_valid(self, user: User, family: SessionFamily | None) -> bool:
        return (
            family is not None
            and family.user_id == user.id
            and user.is_active
            and user.email_verified
            and family.revoked_at is None
            and family.expires_at > self._now()
            and family.issued_security_version == user.security_version
        )

    def _live_principal(self, principal: Principal, *, lock: bool = False) -> Principal:
        user = (
            self._locked_user(principal.user_id)
            if lock
            else self.session.get(User, principal.user_id, populate_existing=True)
        )
        family = self.session.get(SessionFamily, principal.sid, populate_existing=True)
        if user is None or not self._session_valid(user, family):
            raise self._unauthenticated()
        return self._principal(user, principal.sid)

    def require_permission(
        self, principal: Principal, permission: str, *, lock: bool = False
    ) -> Principal:
        """Recheck live account/session/grants at a service operation boundary."""
        current = self._live_principal(principal, lock=lock)
        if permission not in current.permissions:
            raise AuthError(403, "forbidden", "This action is not permitted.")
        return current

    def authenticate(self, access_token: str) -> Principal:
        try:
            claims = self.security.decode_access_token(access_token)
            user_id, sid = UUID(str(claims["sub"])), UUID(str(claims["sid"]))
            security_version = claims["sv"]
        except (ValueError, KeyError, TypeError):
            raise self._unauthenticated() from None
        user = self.session.get(User, user_id, populate_existing=True)
        family = self.session.get(SessionFamily, sid, populate_existing=True)
        if (
            user is None
            or not self._session_valid(user, family)
            or security_version != user.security_version
        ):
            raise self._unauthenticated()
        return self._principal(user, sid)

    def _cancel_notifications(self, user_id: UUID, purpose: str | None = None) -> None:
        statement = update(Notification).where(
            Notification.user_id == user_id,
            Notification.status.in_(("PENDING", "SENDING", "FAILED")),
        )
        if purpose is not None:
            statement = statement.where(Notification.template == purpose)
        self.session.execute(
            statement.values(
                status="FAILED",
                payload_encrypted=None,
                last_error_code="SUPERSEDED",
                claim_id=None,
                lease_until=None,
            )
        )

    def _account_token(self, user: User, purpose: str) -> None:
        now = self._now()
        self.session.execute(
            update(AccountToken)
            .where(
                AccountToken.user_id == user.id,
                AccountToken.token_purpose == purpose,
                AccountToken.used_at.is_(None),
                AccountToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        self._cancel_notifications(user.id, purpose)
        minutes = (
            self.settings.verification_token_expire_minutes
            if purpose == "VERIFY_EMAIL"
            else self.settings.reset_token_expire_minutes
        )
        expires_at = now + timedelta(minutes=minutes)
        raw = self.security.new_secret()
        token = AccountToken(
            id=uuid4(),
            user_id=user.id,
            token_purpose=purpose,
            token_hash=self.security.digest(raw),
            issued_security_version=user.security_version,
            created_at=now,
            expires_at=expires_at,
        )
        notification = Notification(
            id=uuid4(),
            user_id=user.id,
            recipient=user.email,
            template=purpose,
            dedup_key=f"{purpose}:{token.id}",
            payload_encrypted=self.security.encrypt_payload(
                {"token": raw, "purpose": purpose, "expires_at": expires_at.isoformat()}
            ),
            status="PENDING",
            attempts=0,
            next_attempt_at=now,
        )
        self.session.add_all([token, notification])
        self.notification_ids.append(notification.id)

    def register(
        self,
        email: str,
        full_name: str,
        password: str,
        privacy_accepted: bool,
        ip: str,
        request_id: str,
    ) -> User:
        self._rate("register", email, ip, request_id)
        if not privacy_accepted:
            raise AuthError(422, "privacy_required", "Privacy acceptance is required.")
        # The atomic insert also serializes concurrent registrations for the same address.
        now = self._now()
        user_id = uuid4()
        result = self.session.scalar(
            insert(User)
            .values(
                id=user_id,
                email=email,
                full_name=full_name,
                password_hash=self.security.hash_password(password),
                is_active=True,
                email_verified=False,
                security_version=1,
                privacy_accepted_at=now,
            )
            .on_conflict_do_nothing(index_elements=[User.email])
            .returning(User.id)
        )
        if result is None:
            self._audit("auth.registration_duplicate", request_id)
            raise AuthError(
                409,
                "registration_unavailable",
                "Registration could not be completed.",
                persist_changes=True,
            )
        user = self._locked_user(user_id)
        role = self.session.scalar(select(Role).where(Role.code == "APPLICANT"))
        if user is None or role is None:
            raise AuthError(
                503, "reference_data_unavailable", "Service is temporarily unavailable."
            )
        self.session.add(UserRole(user_id=user.id, role_id=role.id))
        self._account_token(user, "VERIFY_EMAIL")
        self._audit("auth.registered", request_id, actor_id=user.id, target_id=user.id)
        self.session.flush()
        return user

    def resend_verification(self, email: str, ip: str, request_id: str) -> None:
        self._rate("resend_verification", email, ip, request_id)
        user = self.session.scalar(
            select(User)
            .where(User.email == email)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if user is not None and user.is_active and not user.email_verified:
            self._account_token(user, "VERIFY_EMAIL")
            self._audit("auth.verification_requested", request_id, target_id=user.id)
        else:
            self._audit("auth.verification_requested", request_id)

    def forgot_password(self, email: str, ip: str, request_id: str) -> None:
        self._rate("forgot_password", email, ip, request_id)
        user = self.session.scalar(
            select(User)
            .where(User.email == email)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if user is not None and user.is_active and user.email_verified:
            self._account_token(user, "RESET_PASSWORD")
            self._audit("auth.password_reset_requested", request_id, target_id=user.id)
        else:
            self._audit("auth.password_reset_requested", request_id)

    def _consume_account_token(
        self, raw: str, purpose: str, request_id: str
    ) -> tuple[User, AccountToken]:
        digest = self.security.digest(raw)
        user_id = self.session.scalar(
            select(AccountToken.user_id).where(AccountToken.token_hash == digest)
        )
        user = self._locked_user(user_id) if user_id is not None else None
        token = self.session.scalar(
            select(AccountToken)
            .where(AccountToken.token_hash == digest)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if (
            user is None
            or token is None
            or not user.is_active
            or token.token_purpose != purpose
            or token.used_at is not None
            or token.revoked_at is not None
            or token.expires_at <= self._now()
            or token.issued_security_version != user.security_version
        ):
            self._audit("auth.account_token_rejected", request_id, details={"purpose": purpose})
            raise AuthError(
                400,
                "invalid_token",
                "The account token is invalid or expired.",
                persist_changes=True,
            )
        return user, token

    def verify_email(self, token: str, ip: str, request_id: str) -> User:
        self._rate("verify_email", self.security.digest(token), ip, request_id)
        user, account_token = self._consume_account_token(token, "VERIFY_EMAIL", request_id)
        now = self._now()
        account_token.used_at = now
        user.email_verified = True
        self.session.execute(
            update(AccountToken)
            .where(
                AccountToken.user_id == user.id,
                AccountToken.token_purpose == "VERIFY_EMAIL",
                AccountToken.id != account_token.id,
                AccountToken.used_at.is_(None),
                AccountToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        self._cancel_notifications(user.id, "VERIFY_EMAIL")
        self._audit("auth.email_verified", request_id, actor_id=user.id, target_id=user.id)
        return user

    def _tokens(
        self, user: User, family: SessionFamily, raw_refresh: str, nonce: str
    ) -> SessionTokens:
        return SessionTokens(
            access_token=self.security.create_access_token(
                user.id, family.id, user.security_version
            ),
            refresh_token=raw_refresh,
            csrf_nonce=nonce,
            csrf_cookie=self.security.create_csrf_cookie(nonce, family.id),
            principal=self._principal(user, family.id),
        )

    def _new_session(self, user: User) -> SessionTokens:
        now = self._now()
        nonce = self.security.new_secret(32)
        family = SessionFamily(
            id=uuid4(),
            user_id=user.id,
            issued_security_version=user.security_version,
            csrf_token_hash=self.security.digest(nonce),
            created_at=now,
            expires_at=now + timedelta(days=self.settings.refresh_token_expire_days),
        )
        raw_refresh = self.security.new_secret()
        self.session.add(family)
        self.session.flush()
        self.session.add(
            RefreshToken(
                id=uuid4(),
                token_family_id=family.id,
                token_hash=self.security.digest(raw_refresh),
                created_at=now,
                expires_at=family.expires_at,
            )
        )
        return self._tokens(user, family, raw_refresh, nonce)

    def login(self, email: str, password: str, ip: str, request_id: str) -> SessionTokens:
        self._rate("login", email, ip, request_id)
        user = self.session.scalar(
            select(User)
            .where(User.email == email)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if user is None:
            self.security.dummy_verify(password)
            password_valid = False
        else:
            password_valid = self.security.verify_password(password, user.password_hash)
        if user is None or not password_valid or not user.is_active or not user.email_verified:
            self._audit("auth.login_rejected", request_id)
            raise AuthError(
                401,
                "invalid_credentials",
                "The email or password is invalid.",
                persist_changes=True,
            )
        if self.security.needs_rehash(user.password_hash):
            user.password_hash = self.security.hash_password(password)
        user.last_login_at = self._now()
        tokens = self._new_session(user)
        self._audit("auth.login_succeeded", request_id, actor_id=user.id, target_id=user.id)
        return tokens

    def _revoke_family(self, family: SessionFamily, now: datetime) -> None:
        if family.revoked_at is None:
            family.revoked_at = now
        self.session.execute(
            update(RefreshToken)
            .where(RefreshToken.token_family_id == family.id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )

    def refresh(self, raw_refresh: str, csrf_nonce: str, ip: str, request_id: str) -> SessionTokens:
        if not raw_refresh:
            # Anonymous browser startup has no credential to rotate. Do not group
            # all such visitors under one shared empty-credential identity bucket.
            raise self._unauthenticated()
        self._rate("refresh", self.security.digest(raw_refresh), ip, request_id)
        digest = self.security.digest(raw_refresh)
        user_id = self.session.scalar(
            select(SessionFamily.user_id)
            .join(RefreshToken, RefreshToken.token_family_id == SessionFamily.id)
            .where(RefreshToken.token_hash == digest)
        )
        user = self._locked_user(user_id) if user_id is not None else None
        token = self.session.scalar(
            select(RefreshToken)
            .where(RefreshToken.token_hash == digest)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        family = (
            self.session.scalar(
                select(SessionFamily)
                .where(SessionFamily.id == token.token_family_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if token is not None
            else None
        )
        if token is not None and family is not None and token.consumed_at is not None:
            self._revoke_family(family, self._now())
            self._audit(
                "auth.refresh_reuse_detected",
                request_id,
                target_id=family.id,
                target_type="session_family",
            )
            raise AuthError(
                401, "unauthenticated", "Authentication is required.", persist_changes=True
            )
        if (
            user is None
            or token is None
            or family is None
            or not self._session_valid(user, family)
            or token.revoked_at is not None
            or token.expires_at <= self._now()
        ):
            self._audit("auth.refresh_rejected", request_id)
            raise AuthError(
                401, "unauthenticated", "Authentication is required.", persist_changes=True
            )
        if not secrets.compare_digest(family.csrf_token_hash, self.security.digest(csrf_nonce)):
            self._audit("auth.csrf_rejected", request_id)
            raise AuthError(
                403, "csrf_rejected", "The request could not be verified.", persist_changes=True
            )
        now = self._now()
        token.consumed_at = now
        raw = self.security.new_secret()
        nonce = self.security.new_secret(32)
        family.csrf_token_hash = self.security.digest(nonce)
        self.session.add(
            RefreshToken(
                id=uuid4(),
                token_family_id=family.id,
                token_hash=self.security.digest(raw),
                created_at=now,
                expires_at=family.expires_at,
            )
        )
        self._audit(
            "auth.refreshed",
            request_id,
            actor_id=user.id,
            target_id=family.id,
            target_type="session_family",
        )
        return self._tokens(user, family, raw, nonce)

    def logout(
        self, principal: Principal | None, request_id: str, raw_refresh: str | None = None
    ) -> None:
        family_id: UUID | None = principal.sid if principal is not None else None
        user_id: UUID | None = principal.user_id if principal is not None else None
        if principal is None and raw_refresh:
            result = self.session.execute(
                select(SessionFamily.id, SessionFamily.user_id)
                .join(RefreshToken, RefreshToken.token_family_id == SessionFamily.id)
                .where(RefreshToken.token_hash == self.security.digest(raw_refresh))
            ).one_or_none()
            if result is not None:
                family_id, user_id = result
        if family_id is None or user_id is None:
            return
        user = self._locked_user(user_id)
        family = self.session.get(SessionFamily, family_id, populate_existing=True)
        if user is not None and family is not None and family.user_id == user.id:
            self._revoke_family(family, self._now())
            self._audit(
                "auth.logged_out",
                request_id,
                actor_id=user.id,
                target_id=family.id,
                target_type="session_family",
            )

    def _revoke_credentials(self, user: User) -> None:
        now = self._now()
        self.session.execute(
            update(SessionFamily)
            .where(SessionFamily.user_id == user.id, SessionFamily.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        family_ids = select(SessionFamily.id).where(SessionFamily.user_id == user.id)
        self.session.execute(
            update(RefreshToken)
            .where(RefreshToken.token_family_id.in_(family_ids), RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        self.session.execute(
            update(AccountToken)
            .where(AccountToken.user_id == user.id, AccountToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        self._cancel_notifications(user.id)

    def reset_password(self, token: str, password: str, ip: str, request_id: str) -> None:
        self._rate("reset_password", self.security.digest(token), ip, request_id)
        user, account_token = self._consume_account_token(token, "RESET_PASSWORD", request_id)
        account_token.used_at = self._now()
        user.password_hash = self.security.hash_password(password)
        user.security_version += 1
        self._revoke_credentials(user)
        self._audit("auth.password_reset", request_id, actor_id=user.id, target_id=user.id)

    def change_password(
        self, principal: Principal, current_password: str, password: str, request_id: str
    ) -> None:
        current = self._live_principal(principal, lock=True)
        self._rate("change_password", str(current.user_id), "", request_id)
        user = self.session.get(User, current.user_id)
        if user is None:
            raise self._unauthenticated()
        if not self.security.verify_password(current_password, user.password_hash):
            self._audit("auth.password_change_rejected", request_id, actor_id=user.id)
            raise AuthError(
                401, "invalid_credentials", "The current password is invalid.", persist_changes=True
            )
        user.password_hash = self.security.hash_password(password)
        user.security_version += 1
        self._revoke_credentials(user)
        self._audit("auth.password_changed", request_id, actor_id=user.id, target_id=user.id)

    @staticmethod
    def _require_admin(principal: Principal, permission: str) -> None:
        if "ADMINISTRATOR" not in principal.roles or permission not in principal.permissions:
            raise AuthError(403, "forbidden", "This action is not permitted.")

    def get_user(self, principal: Principal, user_id: UUID) -> User:
        current = self._live_principal(principal)
        if user_id != current.user_id and (
            "ADMINISTRATOR" not in current.roles or "user:manage" not in current.permissions
        ):
            raise AuthError(404, "not_found", "The account was not found.")
        user = self.session.get(User, user_id, populate_existing=True)
        if user is None:
            raise AuthError(404, "not_found", "The account was not found.")
        return user

    def update_profile(self, principal: Principal, full_name: str, request_id: str) -> User:
        current = self._live_principal(principal, lock=True)
        if "profile:manage_own" not in current.permissions:
            raise AuthError(403, "forbidden", "This action is not permitted.")
        user = self.session.get(User, current.user_id)
        if user is None:
            raise self._unauthenticated()
        user.full_name = full_name
        self._audit("user.profile_updated", request_id, actor_id=user.id, target_id=user.id)
        self.session.flush()
        return user

    def list_users(self, principal: Principal, page: int = 1, page_size: int = 20) -> UserPage:
        current = self._live_principal(principal)
        self._require_admin(current, "user:manage")
        if page < 1 or page_size < 1 or page_size > 100:
            raise AuthError(422, "invalid_pagination", "Pagination is invalid.")
        total = self.session.scalar(select(func.count()).select_from(User)) or 0
        users = list(
            self.session.scalars(
                select(User)
                .order_by(User.created_at.desc(), User.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return UserPage(users=users, total=total, page=page, page_size=page_size)

    def _admin_target(
        self, principal: Principal, user_id: UUID, permission: str
    ) -> tuple[Principal, User]:
        # Stable ordering avoids deadlocks when two administrators modify one another.
        users = {
            user.id: user
            for user in self.session.scalars(
                select(User)
                .where(User.id.in_({principal.user_id, user_id}))
                .order_by(User.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        }
        current = self._live_principal(principal)
        self._require_admin(current, permission)
        target = users.get(user_id)
        if target is None:
            raise AuthError(404, "not_found", "The account was not found.")
        return current, target

    def set_status(
        self, principal: Principal, user_id: UUID, is_active: bool, request_id: str
    ) -> User:
        current, user = self._admin_target(principal, user_id, "user:manage")
        if user.is_active != is_active:
            user.is_active = is_active
            user.security_version += 1
            self._revoke_credentials(user)
        self._audit(
            "user.status_changed",
            request_id,
            actor_id=current.user_id,
            target_id=user.id,
            details={"is_active": is_active},
        )
        self.session.flush()
        return user

    def set_roles(
        self, principal: Principal, user_id: UUID, role_codes: list[str], request_id: str
    ) -> User:
        current, user = self._admin_target(principal, user_id, "role:manage")
        allowed = {"APPLICANT", "LOAN_OFFICER", "RISK_ANALYST", "ADMINISTRATOR", "QA_ENGINEER"}
        codes = set(role_codes)
        if not codes or len(codes) != len(role_codes) or not codes.issubset(allowed):
            raise AuthError(422, "invalid_roles", "The role selection is invalid.")
        roles = list(self.session.scalars(select(Role).where(Role.code.in_(codes))))
        if len(roles) != len(codes):
            raise AuthError(
                503, "reference_data_unavailable", "Service is temporarily unavailable."
            )
        if set(self.roles_for_user(user.id)) != codes:
            self.session.execute(delete(UserRole).where(UserRole.user_id == user.id))
            for role in roles:
                self.session.add(
                    UserRole(user_id=user.id, role_id=role.id, assigned_by=current.user_id)
                )
            user.security_version += 1
            self._revoke_credentials(user)
        self._audit(
            "user.roles_changed",
            request_id,
            actor_id=current.user_id,
            target_id=user.id,
            details={"roles": sorted(codes)},
        )
        self.session.flush()
        return user
