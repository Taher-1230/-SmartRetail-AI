from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class ApiError(Exception):
    """Domain HTTP exception serialized with consistent code and detail fields."""

    def __init__(
        self,
        status_code: int,
        detail: str,
        code: str,
        field_errors: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.code = code
        self.field_errors = field_errors


async def api_error_handler(_request: Request, exc: ApiError) -> JSONResponse:
    payload: dict[str, Any] = {
        "detail": exc.detail,
        "code": exc.code,
    }
    if exc.field_errors:
        payload["fieldErrors"] = exc.field_errors
    return JSONResponse(status_code=exc.status_code, content=payload)


async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    field_errors: list[dict[str, str]] = []
    for err in exc.errors():
        loc = [str(part) for part in err.get("loc", []) if part not in {"body", "query", "path"}]
        field_name = ".".join(loc) if loc else "request"
        field_errors.append({"field": field_name, "message": err.get("msg", "Invalid value")})

    first_msg = field_errors[0]["message"] if field_errors else "Validation error"
    return JSONResponse(
        status_code=422,
        content={
            "detail": first_msg,
            "code": "VALIDATION_ERROR",
            "fieldErrors": field_errors,
        },
    )
