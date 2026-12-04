"""Dedicated desktop launcher for FastAPI + Uvicorn (packaged PyInstaller or dev venv).

Security guarantees:
- Binds strictly to loopback (127.0.0.1 / ::1).
- Never reads DB credentials, JWT secrets, or launch tokens from CLI arguments.
- Requires valid SMARTRETAIL_DESKTOP_MODE, SMARTRETAIL_DESKTOP_TOKEN, and JWT_SECRET_KEY in env.
- Redirects sanitized rotating logs into the environment-separated AppData directory.
"""

import argparse
import logging
from logging.handlers import RotatingFileHandler
import os
import re
import sys

import uvicorn

SECRET_PATTERNS = [
    re.compile(r"postgres(?:ql)?(?:\+psycopg)?://[^\s'\"<>]+", re.IGNORECASE),
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
    re.compile(r"(smartretail_access_token=)[^\s;]+", re.IGNORECASE),
    re.compile(r"(x-smartretail-desktop-token[:=]\s*)[^\s'\"]+", re.IGNORECASE),
]


def sanitize_log_text(message: str) -> str:
    cleaned = message
    for pat in SECRET_PATTERNS:
        cleaned = pat.sub("[REDACTED]", cleaned)
    return cleaned


class RedactingLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
            redacted = sanitize_log_text(rendered)
            if redacted != rendered:
                record.msg = redacted
                record.args = ()
        except Exception:
            pass
        return True


def _configure_logging(log_file_path: str) -> None:
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    filt = RedactingLogFilter()

    file_handler = RotatingFileHandler(
        log_file_path,
        maxBytes=2 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    file_handler.addFilter(filt)
    root_logger.addHandler(file_handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SmartRetail Desktop Backend Entry")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)

    if args.host not in {"127.0.0.1", "::1"}:
        sys.stderr.write("Refusing non-loopback host binding in desktop mode.\n")
        return 2

    if not (1024 <= args.port <= 65535):
        sys.stderr.write("Port must be between 1024 and 65535.\n")
        return 2

    if getattr(sys, "frozen", False):
        os.environ["SMARTRETAIL_IGNORE_DOTENV"] = "1"
        os.environ.setdefault("APP_ENV", "production")

    desktop_token = os.environ.get("SMARTRETAIL_DESKTOP_TOKEN", "")
    jwt_secret = os.environ.get("JWT_SECRET_KEY", "")
    if os.environ.get("SMARTRETAIL_DESKTOP_MODE", "").lower() not in {"1", "true", "yes"}:
        sys.stderr.write("SMARTRETAIL_DESKTOP_MODE must be enabled.\n")
        return 2
    if len(desktop_token) < 32 or len(jwt_secret) < 32:
        sys.stderr.write("Desktop security tokens missing or insufficient length.\n")
        return 2

    from app.config import get_settings
    from app.utils.app_paths import resolve_app_data_paths

    get_settings.cache_clear()
    settings = get_settings()
    app_paths = resolve_app_data_paths(
        app_env=settings.app_env,
        desktop_mode=settings.desktop_mode,
        explicit_root=settings.desktop_data_dir,
    )
    _configure_logging(str(app_paths.logs / "backend.log"))

    from app.main import app

    config = uvicorn.Config(
        app,
        host=args.host,
        port=args.port,
        log_level="info",
        access_log=False,
    )
    server = uvicorn.Server(config)
    app.state.uvicorn_server = server
    server.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
