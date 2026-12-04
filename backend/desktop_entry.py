"""Dedicated desktop launcher and offline maintenance CLI for FastAPI + Uvicorn.

Security & Offline Guarantees:
- Binds strictly to loopback (127.0.0.1 / ::1).
- Never reads DB credentials, JWT secrets, or launch tokens from CLI arguments.
- Automatically initializes/migrates local SQLite DB in %LOCALAPPDATA% unless DATABASE_URL overrides.
- Supports exclusive-process backup verification (--verify-backup) and atomic restore (--restore-file).
- Redirects sanitized rotating logs into environment-separated AppData logs/backend.log.
"""

import argparse
from contextlib import nullcontext
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import sys

import uvicorn

SECRET_PATTERNS = [
    re.compile(r"postgres(?:ql)?(?:\+psycopg)?://[^\s'\"<>]+", re.IGNORECASE),
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
    re.compile(r"(smartretail_access_token=)[^\s;]+", re.IGNORECASE),
    re.compile(r"(x-smartretail-desktop-token[:=]\s*)[^\s'\"]+", re.IGNORECASE),
    re.compile(r"SR-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}", re.IGNORECASE),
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
    parser.add_argument("--verify-backup", default="")
    parser.add_argument("--restore-file", default="")
    args = parser.parse_args(argv)

    if getattr(sys, "frozen", False):
        os.environ["SMARTRETAIL_IGNORE_DOTENV"] = "1"
        os.environ.setdefault("APP_ENV", "production")

    if args.verify_backup or args.restore_file:
        from app.config import get_settings
        from app.utils.app_paths import resolve_app_data_paths

        get_settings.cache_clear()
        settings = get_settings()
        app_paths = resolve_app_data_paths(
            app_env=settings.app_env,
            desktop_mode=settings.desktop_mode,
            explicit_root=settings.desktop_data_dir,
            active_env=settings.active_env,
        )

        from app.utils.errors import ApiError
        from app.utils.ledger_files import own_ledger, require_managed_paths

        if not settings.uses_managed_desktop_database:
            sys.stderr.write(json.dumps({"detail": "Managed desktop SQLite is required.", "code": "BACKUP_UNSUPPORTED_ENGINE"}) + "\n")
            return 1
        try:
            require_managed_paths(app_paths, settings.active_env)
        except ApiError as exc:
            sys.stderr.write(json.dumps({"detail": exc.detail, "code": exc.code}) + "\n")
            return 1

        if args.verify_backup:
            from app.services.backup_service import verify_backup_candidate
            from app.utils.app_paths import read_db_state

            state = read_db_state(app_paths)
            instance = state.get("dbInstanceId") if state.get("initialized") else None
            res = verify_backup_candidate(
                backup_file=Path(args.verify_backup),
                staging_dir=app_paths.staging,
                expected_environment=settings.active_env,
                expected_db_instance_id=str(instance) if instance else None,
            )
            sys.stdout.write(json.dumps(res.model_dump(by_alias=True)) + "\n")
            return 0 if res.valid else 1

        from app.services.restore_authorization import consume_native_restore_permit
        from app.services.restore_service import execute_staged_atomic_restore

        try:
            source = Path(args.restore_file).resolve()
            with own_ledger(app_paths, settings.active_env) as ownership:
                permit = consume_native_restore_permit(
                    app_paths, ownership, source, os.environ.get("SMARTRETAIL_RESTORE_GRANT", ""),
                )
                res = execute_staged_atomic_restore(
                    paths=app_paths, backup_file=source, environment=settings.active_env,
                    actor=permit.actor, recovery=permit.actor is None,
                    confirm_migration=permit.confirm_migration, expected_sha256=permit.backup_sha256,
                    ownership=ownership,
                )
            sys.stdout.write(json.dumps(res.model_dump(by_alias=True)) + "\n")
            return 0
        except ApiError as exc:
            sys.stderr.write(json.dumps({"detail": exc.detail, "code": exc.code}) + "\n")
            return 1
        except Exception:
            sys.stderr.write(json.dumps({"detail": "The database restore could not be completed safely.", "code": "RESTORE_FAILED"}) + "\n")
            return 1

    if args.host not in {"127.0.0.1", "::1"}:
        sys.stderr.write("Refusing non-loopback host binding in desktop mode.\n")
        return 2

    if not (1024 <= args.port <= 65535):
        sys.stderr.write("Port must be between 1024 and 65535.\n")
        return 2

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
        active_env=settings.active_env,
    )

    _configure_logging(str(app_paths.logs / "backend.log"))

    from app.services import backup_service, sqlite_bootstrap
    from app.database import request_db_session, reset_engine
    from app.main import app
    from app.services.restore_authorization import clear_native_restore_permit
    from app.utils.errors import ApiError
    from app.utils.ledger_files import own_ledger

    managed = settings.uses_managed_desktop_database
    try:
        with own_ledger(app_paths, settings.active_env) if managed else nullcontext() as ownership:
            try:
                app.state.ledger_ownership = ownership
                if managed:
                    clear_native_restore_permit(app_paths)
                boot = sqlite_bootstrap.inspect_runtime_bootstrap_status()
                app.state.bootstrap_status = boot
                if boot.database_status == "ready" and boot.database_dialect == "sqlite":
                    with request_db_session() as db:
                        backup_service.maybe_run_catchup_backup(db, app_paths, app_paths.db_file)

                config = uvicorn.Config(app, host=args.host, port=args.port, log_level="info", access_log=False)
                server = uvicorn.Server(config)
                app.state.uvicorn_server = server
                server.run()
            finally:
                reset_engine()
                app.state.ledger_ownership = None
    except ApiError as exc:
        sys.stderr.write(exc.detail + "\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
