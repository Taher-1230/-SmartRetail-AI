from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.config import get_settings
from app.database import DatabaseConfigurationError, get_engine
from app.routers import auth, categories, dashboard, inventory, products, sales, users
from app.utils.errors import ApiError, api_error_handler, validation_error_handler

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    docs_url="/api/docs" if settings.app_env != "production" else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Idempotency-Key"],
)

app.add_exception_handler(ApiError, api_error_handler)  # type: ignore[arg-type]
app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(categories.router)
app.include_router(products.router)
app.include_router(inventory.router)
app.include_router(sales.router)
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
