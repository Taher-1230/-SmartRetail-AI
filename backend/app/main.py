import hashlib
import hmac
import re
import secrets
from urllib.parse import urlparse

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.config import get_settings
from app.database import (
    DatabaseCompatibilityError,
    DatabaseConfigurationError,
    MaintenanceModeError,
    get_engine,
    is_maintenance_mode,
    track_db_request,
)
from app.routers import (
    auth,
    backups,
    categories,
    dashboard,
    finance,
    import_export,
    insights,
    inventory,
    operations,
    orders,
    products,
    purchases,
    returns,
    sales,
    setup,
    store_settings,
    suppliers,
    system,
    users,
)
from app.utils.errors import ApiError, api_error_handler, validation_error_handler

NONCE_RE = re.compile(r"^[A-Fa-f0-9]{16,64}$")

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="1.0.0-rc.1",
    docs_url="/api/docs" if settings.app_env != "production" and not settings.desktop_mode else None,
    redoc_url=None,
    openapi_url="/openapi.json" if settings.app_env != "production" and not settings.desktop_mode else None,
)


@app.middleware("http")
async def maintenance_mode_middleware(request: Request, call_next):
    """Block business requests while the ledger is in maintenance or recovery."""
    if is_maintenance_mode() and request.url.path not in {"/health", "/api/system/status"}:
        return JSONResponse(
            status_code=503,
            content={
                "detail": "Database maintenance or backup restore is in progress. Please wait.",
                "code": "MAINTENANCE_MODE",
            },
        )
    boot = getattr(request.app.state, "bootstrap_status", None)
    path = request.url.path
    if (
        boot is not None
        and boot.database_status == "recovery_required"
        and get_settings().uses_managed_desktop_database
        and path.startswith("/api/")
        and path != "/api/system/status"
    ):
        return JSONResponse(
            status_code=503,
            content={
                "detail": "Restore the local database before using retail operations.",
                "code": "DATABASE_RECOVERY_REQUIRED",
            },
        )
    return await call_next(request)


@app.middleware("http")
async def csrf_protection_middleware(request: Request, call_next):
    """Protect cookie-authenticated state-changing requests from CSRF attacks."""
    current = get_settings()
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        if request.cookies.get(current.cookie_name):
            allowed = set(current.cors_origin_list)
            origin = request.headers.get("origin")
            referer = request.headers.get("referer")
            if origin:
                if origin.rstrip("/") not in allowed:
                    return JSONResponse(
                        status_code=403,
                        content={"detail": "CSRF check failed: untrusted Origin.", "code": "CSRF_ORIGIN_DENIED"},
                    )
            elif referer:
                parsed = urlparse(referer)
                ref_origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
                if ref_origin not in allowed:
                    return JSONResponse(
                        status_code=403,
                        content={"detail": "CSRF check failed: untrusted Referer.", "code": "CSRF_ORIGIN_DENIED"},
                    )

            content_type = request.headers.get("content-type", "").lower()
            content_len = request.headers.get("content-length")
            if content_len and content_len != "0":
                if not (
                    content_type.startswith("application/json")
                    or content_type.startswith("multipart/form-data")
                ):
                    return JSONResponse(
                        status_code=403,
                        content={
                            "detail": "CSRF check failed: unsupported mutation Content-Type.",
                            "code": "CSRF_CONTENT_TYPE_DENIED",
                        },
                    )

    return await call_next(request)


@app.middleware("http")
async def desktop_token_middleware(request: Request, call_next):
    """Enforce per-launch desktop authentication token for all non-OPTIONS API routes in desktop mode."""
    current = get_settings()
    if not current.desktop_mode:
        return await call_next(request)

    if request.method == "OPTIONS":
        return await call_next(request)

    token_configured = bool(current.desktop_token and len(current.desktop_token) >= 32)
    path = request.url.path

    if path == "/health":
        return await call_next(request)

    if path.startswith("/_internal/") and request.headers.get("origin") is not None:
        return JSONResponse(status_code=403, content={"detail": "Desktop Main access is required.", "code": "DESKTOP_ACCESS_DENIED"})

    if not token_configured:
        return JSONResponse(
            status_code=503,
            content={
                "detail": "Desktop security configuration is missing. Fail-closed protection active.",
                "code": "DESKTOP_SECURITY_UNCONFIGURED",
            },
        )

    supplied = request.headers.get("x-smartretail-desktop-token", "")
    if not supplied or not secrets.compare_digest(supplied, current.desktop_token):
        return JSONResponse(
            status_code=403,
            content={
                "detail": "Forbidden: missing or invalid local desktop session token.",
                "code": "DESKTOP_ACCESS_DENIED",
            },
        )

    return await call_next(request)


# Register CORSMiddleware last so it runs outermost and answers OPTIONS preflights cleanly.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        "Idempotency-Key",
        "X-Requested-With",
    ],
)


async def database_configuration_handler(_request: Request, _exc: DatabaseConfigurationError) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "detail": "Database is not configured. Complete setup before using retail operations.",
            "code": "DATABASE_UNCONFIGURED",
        },
    )


async def database_operational_handler(_request: Request, _exc: OperationalError) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "detail": "Database connection is currently unavailable.",
            "code": "DATABASE_UNAVAILABLE",
        },
    )


async def maintenance_mode_handler(_request: Request, exc: MaintenanceModeError) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": str(exc), "code": "MAINTENANCE_MODE"})


async def database_compatibility_handler(_request: Request, exc: DatabaseCompatibilityError) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": str(exc), "code": "DATABASE_RECOVERY_REQUIRED"})


app.add_exception_handler(ApiError, api_error_handler)  # type: ignore[arg-type]
app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
app.add_exception_handler(DatabaseConfigurationError, database_configuration_handler)  # type: ignore[arg-type]
app.add_exception_handler(OperationalError, database_operational_handler)  # type: ignore[arg-type]
app.add_exception_handler(MaintenanceModeError, maintenance_mode_handler)  # type: ignore[arg-type]
app.add_exception_handler(DatabaseCompatibilityError, database_compatibility_handler)  # type: ignore[arg-type]

app.include_router(system.router)
app.include_router(setup.router)
app.include_router(backups.router)
app.include_router(backups.internal_router)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(store_settings.router)
app.include_router(categories.router)
app.include_router(products.router)
app.include_router(inventory.router)
app.include_router(sales.router)
app.include_router(suppliers.router)
app.include_router(finance.router)
app.include_router(operations.router)
app.include_router(orders.router)
app.include_router(purchases.router)
app.include_router(returns.router)
app.include_router(import_export.router)
app.include_router(dashboard.router)
app.include_router(insights.router)


@app.get("/health", tags=["System"])
def health_check(
    request: Request,
    nonce: str | None = Query(default=None),
) -> JSONResponse:
    current = get_settings()
    mode = "desktop" if current.desktop_mode else "web"
    headers: dict[str, str] = {}

    if (
        current.desktop_mode
        and nonce
        and NONCE_RE.match(nonce)
        and current.desktop_token
        and len(current.desktop_token) >= 32
    ):
        proof = hmac.new(
            current.desktop_token.encode("utf-8"),
            nonce.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        headers["X-SmartRetail-Desktop-Proof"] = proof

    boot = getattr(request.app.state, "bootstrap_status", None)
    if boot is not None and boot.database_status == "recovery_required":
        return JSONResponse(
            status_code=200,
            content={
                "status": "degraded",
                "database": "recovery_required",
                "mode": mode,
                "activeEnvironment": current.active_env,
                "errorCode": boot.error_code,
            },
            headers=headers,
        )

    try:
        with track_db_request(), get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        db_state_label = "connected"
        if boot is not None and boot.database_status == "needs_setup":
            db_state_label = "needs_setup"
        return JSONResponse(
            status_code=200,
            content={
                "status": "ok",
                "database": db_state_label,
                "mode": mode,
                "activeEnvironment": current.active_env,
            },
            headers=headers,
        )
    except DatabaseConfigurationError:
        return JSONResponse(
            status_code=200,
            content={
                "status": "degraded",
                "database": "unconfigured",
                "mode": mode,
                "activeEnvironment": current.active_env,
            },
            headers=headers,
        )
    except Exception:
        return JSONResponse(
            status_code=200,
            content={
                "status": "degraded",
                "database": "unreachable",
                "mode": mode,
                "activeEnvironment": current.active_env,
            },
            headers=headers,
        )


@app.post("/_internal/shutdown", tags=["System"])
async def internal_desktop_shutdown(request: Request) -> JSONResponse:
    """Gracefully stop the local Uvicorn process in desktop mode (protected by desktop_token_middleware)."""
    current = get_settings()
    if not current.desktop_mode:
        return JSONResponse(status_code=404, content={"detail": "Not found", "code": "NOT_FOUND"})

    server = getattr(request.app.state, "uvicorn_server", None)
    if server is None:
        return JSONResponse(status_code=503, content={"detail": "Desktop server is unavailable", "code": "DESKTOP_SERVER_UNAVAILABLE"})
    server.should_exit = True
    return JSONResponse(status_code=200, content={"status": "shutting_down"})
