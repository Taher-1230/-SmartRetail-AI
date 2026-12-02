from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import get_settings
from app.database import DatabaseConfigurationError, get_engine
from app.routers import (
    auth,
    categories,
    dashboard,
    import_export,
    inventory,
    products,
    purchases,
    returns,
    sales,
    store_settings,
    suppliers,
    users,
)
from app.utils.errors import ApiError, api_error_handler, validation_error_handler

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.3.0",
    docs_url="/api/docs" if settings.app_env != "production" else None,
    redoc_url=None,
)


@app.middleware("http")
async def csrf_protection_middleware(request: Request, call_next):
    """Protect cookie-authenticated state-changing requests from CSRF attacks."""
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        auth_header = request.headers.get("authorization", "")
        has_cookie = settings.cookie_name in request.cookies
        if has_cookie and not auth_header.lower().startswith("bearer "):
            allowed = set(settings.cors_origin_list)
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


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Idempotency-Key", "X-Requested-With"],
)

app.add_exception_handler(ApiError, api_error_handler)  # type: ignore[arg-type]
app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(store_settings.router)
app.include_router(categories.router)
app.include_router(products.router)
app.include_router(inventory.router)
app.include_router(sales.router)
app.include_router(suppliers.router)
app.include_router(purchases.router)
app.include_router(returns.router)
app.include_router(import_export.router)
app.include_router(dashboard.router)


@app.get("/health", tags=["System"])
def health_check() -> dict[str, str]:
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except DatabaseConfigurationError:
        return {"status": "degraded", "database": "unconfigured"}
    except Exception:
        return {"status": "degraded", "database": "unreachable"}
