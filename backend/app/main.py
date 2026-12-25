"""Application factory, safe HTTP envelopes, and local account APIs."""

import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from time import perf_counter
from typing import cast
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from app.api.authentication import authentication_router
from app.api.decisions import decision_router
from app.api.dependencies import SessionFactory, create_auth_dependencies
from app.api.finance import finance_router
from app.api.kyc import kyc_router
from app.api.loans import loan_router
from app.api.review_evidence import review_evidence_router
from app.api.review_fulfillment import review_fulfillment_router
from app.api.reviews import review_router
from app.core.auth_config import AuthSettings
from app.core.config import PROJECT_ROOT, Settings
from app.core.kyc_config import KycSettings
from app.core.logging import configure_logging
from app.core.security import Security
from app.db.session import Database
from app.services.authentication import AuthError
from app.services.mailbox import DeliveryMailbox, FileMailbox, MailDispatcher, ResendMailbox

DatabaseProbe = Callable[[], bool]
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def _request_id(request: Request) -> str:
    return cast(str, request.state.request_id)


def create_app(
    settings: Settings | None = None,
    database_probe: DatabaseProbe | None = None,
    session_factory: SessionFactory | None = None,
    auth_settings: AuthSettings | None = None,
    mailbox: DeliveryMailbox | None = None,
    kyc_settings: KycSettings | None = None,
) -> FastAPI:
    """Create a local API; tests may inject a deterministic database probe."""
    configuration = settings if settings is not None else Settings()
    authentication = auth_settings if auth_settings is not None else AuthSettings()
    kyc = (
        kyc_settings
        if kyc_settings is not None
        else KycSettings.for_environment(configuration.app_env)
    )
    if kyc.app_env != configuration.app_env:
        raise ValueError("KYC and application environments must match.")
    if authentication.app_env != configuration.app_env:
        raise ValueError("Authentication and application environments must match.")
    database = (
        Database(configuration) if session_factory is None or database_probe is None else None
    )
    probe = database_probe if database_probe is not None else cast(Database, database).is_ready
    sessions = session_factory if session_factory is not None else cast(Database, database).sessions
    security = Security(authentication)
    if mailbox is not None:
        local_mailbox = mailbox
    elif authentication.mail_provider == "resend":
        # AuthSettings validates both values when Resend is selected.
        assert authentication.resend_api_key is not None
        assert authentication.mail_from_address is not None
        local_mailbox = ResendMailbox(
            authentication.resend_api_key.get_secret_value(),
            authentication.mail_from_address,
        )
    else:
        local_mailbox = FileMailbox(PROJECT_ROOT / ".local" / "mail" / configuration.app_env)
    dispatcher = MailDispatcher(sessions, authentication, local_mailbox)
    logger = configure_logging()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            if database is not None:
                database.close()

    application = FastAPI(
        title=configuration.app_name,
        version=configuration.app_version,
        debug=False,
        docs_url="/api/v1/docs",
        openapi_url="/api/v1/openapi.json",
        redoc_url=None,
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=configuration.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "OPTIONS"],
        allow_headers=[
            "Content-Type",
            "X-Request-ID",
            "X-CSRF-Token",
            "If-Match",
            "Idempotency-Key",
            "X-File-Name",
        ],
        expose_headers=[
            "X-Request-ID",
            "Retry-After",
            "ETag",
            "Idempotent-Replayed",
            "Location",
            "Content-Disposition",
        ],
    )

    @application.middleware("http")
    async def track_request(request: Request, call_next: RequestResponseEndpoint) -> Response:
        incoming_id = request.headers.get("X-Request-ID", "")
        request.state.request_id = (
            incoming_id if REQUEST_ID_PATTERN.fullmatch(incoming_id) else str(uuid4())
        )
        started_at = perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            # A caller must not receive exception text, credentials, or tracebacks.
            response = JSONResponse(
                status_code=500,
                content={
                    "error": {
                        "code": "INTERNAL_ERROR",
                        "message": "The request could not complete.",
                    },
                    "request_id": _request_id(request),
                },
            )
        response.headers["X-Request-ID"] = _request_id(request)
        if request.url.path.startswith(
            (
                "/api/v1/auth",
                "/api/v1/users",
                "/api/v1/applicants",
                "/api/v1/loans",
                "/api/v1/products",
                "/api/v1/kyc",
                "/api/v1/decisions",
                "/api/v1/policies",
                "/api/v1/reviews",
            )
        ):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Pragma"] = "no-cache"
        response.headers["X-Content-Type-Options"] = "nosniff"
        route = request.scope.get("route")
        logger.info(
            "request_completed",
            extra={
                "request_id": _request_id(request),
                "method": request.method,
                "route": getattr(route, "path", "unmatched"),
                "status_code": response.status_code,
                "duration_ms": round((perf_counter() - started_at) * 1000, 2),
            },
        )
        return response

    @application.exception_handler(AuthError)
    async def authentication_error(request: Request, error: AuthError) -> JSONResponse:
        return JSONResponse(
            status_code=error.status_code,
            content={
                "error": {"code": error.code, "message": error.message},
                "request_id": _request_id(request),
            },
            headers={"Retry-After": str(authentication.rate_window_seconds)}
            if error.status_code == 429
            else None,
        )

    @application.exception_handler(RequestValidationError)
    async def validation_error(request: Request, _: RequestValidationError) -> JSONResponse:
        # Pydantic error objects can contain input passwords/tokens and body values.
        return JSONResponse(
            status_code=422,
            content={
                "error": {"code": "validation_error", "message": "The request fields are invalid."},
                "request_id": _request_id(request),
            },
        )

    @application.exception_handler(SQLAlchemyError)
    async def storage_error(request: Request, _: SQLAlchemyError) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={
                "error": {
                    "code": "storage_unavailable",
                    "message": "Service is temporarily unavailable.",
                },
                "request_id": _request_id(request),
            },
        )

    trusted_origins = set(configuration.allowed_origins) | {
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        *(
            {"http://127.0.0.1:8001", "http://localhost:8001"}
            if configuration.app_env == "test"
            else set()
        ),
    }
    dependencies = create_auth_dependencies(sessions, authentication, security, trusted_origins)
    application.include_router(
        authentication_router(
            sessions,
            authentication,
            security,
            dispatcher,
            trusted_origins,
            dependencies,
        )
    )
    application.include_router(finance_router(dependencies))
    application.include_router(loan_router(dependencies))
    application.include_router(kyc_router(dependencies, kyc))
    application.include_router(decision_router(dependencies, kyc))
    application.include_router(review_router(dependencies, dispatcher))
    application.include_router(review_evidence_router(dependencies, dispatcher))
    application.include_router(review_fulfillment_router(dependencies, kyc))

    @application.get("/health/live", tags=["health"])
    async def liveness(request: Request) -> JSONResponse:
        """Prove the HTTP process responds without depending on the database."""
        return JSONResponse(
            content={"data": {"status": "alive"}, "request_id": _request_id(request)}
        )

    @application.get("/health/ready", tags=["health"])
    def readiness(request: Request) -> JSONResponse:
        """Check real PostgreSQL connectivity unless a test explicitly injects it."""
        try:
            database_ready = probe()
        except Exception:
            database_ready = False
        if not database_ready:
            return JSONResponse(
                status_code=503,
                content={
                    "error": {
                        "code": "DATABASE_UNAVAILABLE",
                        "message": "A required service is unavailable.",
                    },
                    "request_id": _request_id(request),
                },
            )
        return JSONResponse(
            content={
                "data": {"status": "ready", "database": "connected"},
                "request_id": _request_id(request),
            }
        )

    @application.get("/api/v1/system/version", tags=["system"])
    async def system_version(request: Request) -> JSONResponse:
        """Expose minimal metadata, also used to guard the isolated QA server."""
        return JSONResponse(
            content={
                "data": {
                    "app_name": configuration.app_name,
                    "version": configuration.app_version,
                    "environment": configuration.app_env,
                },
                "request_id": _request_id(request),
            }
        )

    return application
