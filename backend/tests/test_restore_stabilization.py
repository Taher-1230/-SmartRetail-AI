"""Managed SQLite restore regressions using real request tracking and temporary ledgers."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
import threading
import time
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import is_maintenance_mode, request_db_session, reset_engine, resolve_desktop_app_paths, run_in_write_transaction
from app.dependencies.auth import read_token_claims
from app.main import app
from app.models import Category, User
from app.services import restore_service, sqlite_bootstrap
from app.services.sqlite_ledger import inspect_ledger, open_sqlite_file, sqlite_sidecars
from app.utils.errors import ApiError
from app.utils.ledger_files import own_ledger
from app.utils.rate_limit import auth_rate_limiter
from app.utils.security import create_access_token, hash_password
from desktop_entry import main as desktop_main

TEST_ADMIN = "owner@smartretail.example"
TEST_PASSWORD = "SyntheticOnly!2026"
COOKIE = "smartretail_access_token"
LAUNCH = {"X-SmartRetail-Desktop-Token": "a" * 64}
HEADERS = {**LAUNCH, "Origin": "http://127.0.0.1:5173"}
AUTH_ROUTE = "/_internal/authorize-restore"


@pytest.fixture
def ledger_workspace(tmp_path, monkeypatch):
    with monkeypatch.context() as env:
        for name, value in {
            "APP_ENV": "test",
            "DATABASE_URL": "",
            "SMARTRETAIL_IGNORE_DOTENV": "1",
            "SMARTRETAIL_DESKTOP_MODE": "1",
            "SMARTRETAIL_ACTIVE_ENV": "production",
            "SMARTRETAIL_DATA_DIR": str(tmp_path),
            "SMARTRETAIL_DESKTOP_TOKEN": LAUNCH["X-SmartRetail-Desktop-Token"],
            "JWT_SECRET_KEY": "test-only-" + "b" * 64,
            "CORS_ORIGINS": HEADERS["Origin"],
        }.items():
            env.setenv(name, value)
        get_settings.cache_clear()
        reset_engine()
        auth_rate_limiter.clear_all()
        paths = resolve_desktop_app_paths()
        env.setattr(app.state, "bootstrap_status", sqlite_bootstrap.inspect_runtime_bootstrap_status(), raising=False)
        with TestClient(app) as client:
            setup = client.post(
                "/api/setup/complete", headers=HEADERS,
                json={"storeName": "Restore test ledger", "adminName": "Test Owner",
                      "adminEmail": TEST_ADMIN, "adminPassword": TEST_PASSWORD, "confirmPassword": TEST_PASSWORD},
            )
            assert setup.status_code == 201
            try:
                yield client, paths
            finally:
                reset_engine()
    get_settings.cache_clear()
    auth_rate_limiter.clear_all()


def _snapshot(client: TestClient) -> Path:
    response = client.post("/api/backups", headers=HEADERS, json={})
    assert response.status_code == 201
    return Path(response.json()["filePath"])


def _login(client: TestClient, email: str = TEST_ADMIN, password: str = TEST_PASSWORD) -> None:
    response = client.post("/api/auth/login", headers=HEADERS, json={"email": email, "password": password})
    assert response.status_code == 200


def _add_category(db: Session, name: str) -> None:
    db.add(Category(name=name))


def _commit_category(name: str) -> None:
    with request_db_session() as db:
        run_in_write_transaction(db, lambda tx: _add_category(tx, name))


def _category_names(path: Path) -> set[str]:
    with open_sqlite_file(path) as db:
        return {name for (name,) in db.execute("SELECT name FROM categories")}


def _restore_http(client: TestClient, file: Path):
    return client.post(
        "/api/backups/restore", headers=HEADERS,
        json={"filePath": file.name, "confirmationText": "RESTORE"},
    )


def test_authenticated_http_restore_reopens_and_revokes_existing_sessions(ledger_workspace):
    client, paths = ledger_workspace
    _commit_category("Before snapshot")
    snapshot = _snapshot(client)
    _commit_category("After snapshot")
    prior_cookie = client.cookies.get(COOKIE)
    with own_ledger(paths, "production") as ownership:
        app.state.ledger_ownership = ownership
        try:
            restored = _restore_http(client, snapshot)
        finally:
            app.state.ledger_ownership = None
    assert restored.status_code == 200, restored.json()
    assert restored.json()["requiresRelogin"]
    assert client.cookies.get(COOKIE) is None
    safety = Path(restored.json()["safetyBackupPath"])
    assert "After snapshot" in _category_names(safety)
    assert "After snapshot" not in _category_names(paths.db_file)
    stale = client.get("/api/auth/me", headers={**HEADERS, "Authorization": f"Bearer {prior_cookie}"})
    assert stale.status_code == 401
    _login(client)
    assert client.get("/api/auth/me", headers=HEADERS).status_code == 200
    _commit_category("Writes resume after restore")
    assert "Writes resume after restore" in _category_names(paths.db_file)


@pytest.mark.parametrize("denial, status", [
    ("anonymous", 401), ("employee", 403), ("expired", 401),
    ("renderer origin", 403), ("wrong launch", 403), ("missing confirmation", 422),
])
def test_native_authorization_rejects_unauthorized_cases(ledger_workspace, denial, status):
    client, paths = ledger_workspace
    snapshot = _snapshot(client)
    headers = dict(LAUNCH)
    payload = {"backupPath": str(snapshot), "confirmationText": "RESTORE"}
    if denial == "anonymous":
        client.cookies.clear()
    elif denial == "employee":
        email = "cashier@smartretail.example"
        with request_db_session() as db:
            def employee(tx: Session):
                tx.add(User(name="Test Cashier", email=email, password_hash=hash_password(TEST_PASSWORD), role="employee"))
            run_in_write_transaction(db, employee)
        _login(client, email)
    elif denial == "expired":
        with request_db_session() as db:
            user_id = db.scalar(select(User.id).where(User.email == TEST_ADMIN))
        client.cookies.clear()
        client.cookies.set(COOKIE, create_access_token(str(user_id), "admin", expires_minutes=-1))
    elif denial == "renderer origin":
        headers["Origin"] = HEADERS["Origin"]
    elif denial == "wrong launch":
        headers["X-SmartRetail-Desktop-Token"] = "e" * 64
    else:
        payload.pop("confirmationText")
    denied = client.post(AUTH_ROUTE, headers=headers, json=payload)
    assert denied.status_code == status, denied.json()
    assert not (paths.config / "restore-authorization.json").exists()


def test_native_admin_permit_cli_ownership_binding_and_replay(ledger_workspace, monkeypatch, capsys):
    client, paths = ledger_workspace
    snapshot = _snapshot(client)
    _commit_category("Native restore later record")
    issued = client.post(AUTH_ROUTE, headers=LAUNCH, json={"backupPath": str(snapshot), "confirmationText": "RESTORE"})
    assert issued.status_code == 200, issued.json()
    monkeypatch.setenv("SMARTRETAIL_RESTORE_GRANT", issued.json()["grant"])
    reset_engine()
    with own_ledger(paths, "production"):
        assert desktop_main(["--restore-file", str(snapshot)]) == 1
        assert json.loads(capsys.readouterr().err)["code"] == "LEDGER_IN_USE"
    with monkeypatch.context() as env:
        env.setenv("SMARTRETAIL_ACTIVE_ENV", "demo")
        assert desktop_main(["--restore-file", str(snapshot)]) == 1
        assert json.loads(capsys.readouterr().err)["code"] == "RESTORE_AUTH_REQUIRED"
    with monkeypatch.context() as env:
        env.setenv("SMARTRETAIL_DESKTOP_TOKEN", "d" * 64)
        assert desktop_main(["--restore-file", str(snapshot)]) == 1
        assert json.loads(capsys.readouterr().err)["code"] == "RESTORE_AUTH_REQUIRED"
    assert desktop_main(["--restore-file", str(snapshot)]) == 0
    assert json.loads(capsys.readouterr().out)["restored"] is True
    assert "Native restore later record" not in _category_names(paths.db_file)
    assert desktop_main(["--restore-file", str(snapshot)]) == 1
    assert json.loads(capsys.readouterr().err)["code"] == "RESTORE_AUTH_REQUIRED"


def test_native_permit_recheck_rejects_revoked_admin(ledger_workspace, monkeypatch, capsys):
    client, paths = ledger_workspace
    snapshot = _snapshot(client)
    issued = client.post(AUTH_ROUTE, headers=LAUNCH, json={"backupPath": str(snapshot), "confirmationText": "RESTORE"})
    assert issued.status_code == 200
    monkeypatch.setenv("SMARTRETAIL_RESTORE_GRANT", issued.json()["grant"])
    with request_db_session() as db:
        def revoke(tx: Session):
            user = tx.scalar(select(User).where(User.email == TEST_ADMIN))
            user.token_version += 1
        run_in_write_transaction(db, revoke)
    _commit_category("Original after revocation")
    assert desktop_main(["--restore-file", str(snapshot)]) == 1
    assert json.loads(capsys.readouterr().err)["code"] == "SESSION_REVOKED"
    assert "Original after revocation" in _category_names(paths.db_file)


@pytest.mark.parametrize("destination", ["missing", "corrupt", "new computer"])
def test_native_recovery_requires_backup_admin_and_supports_explicit_migration(
    ledger_workspace, monkeypatch, capsys, tmp_path, destination,
):
    client, paths = ledger_workspace
    snapshot = _snapshot(client)
    original = inspect_ledger(snapshot, immutable=True)
    client.cookies.clear()
    reset_engine()
    if destination == "new computer":
        monkeypatch.setenv("SMARTRETAIL_DATA_DIR", str(tmp_path / "new-computer"))
        get_settings.cache_clear()
        paths = resolve_desktop_app_paths()
    elif destination == "corrupt":
        paths.db_file.write_bytes(b"intentionally damaged test ledger")
    else:
        paths.db_file.unlink()
    assert not sqlite_sidecars(paths.db_file)
    monkeypatch.setattr(app.state, "bootstrap_status", sqlite_bootstrap.inspect_runtime_bootstrap_status())
    payload = {
        "backupPath": str(snapshot), "confirmationText": "RESTORE",
        "confirmMigration": destination == "new computer",
    }
    assert client.post(AUTH_ROUTE, headers=LAUNCH, json=payload).status_code == 401
    payload["recoveryCredentials"] = {"email": TEST_ADMIN, "password": TEST_PASSWORD}
    issued = client.post(AUTH_ROUTE, headers=LAUNCH, json=payload)
    assert issued.status_code == 200, issued.json()
    monkeypatch.setenv("SMARTRETAIL_RESTORE_GRANT", issued.json()["grant"])
    reset_engine()
    assert desktop_main(["--restore-file", str(snapshot)]) == 0
    assert json.loads(capsys.readouterr().out)["restored"] is True
    assert inspect_ledger(paths.db_file, immutable=True).instance_id == original.instance_id
    assert sqlite_bootstrap.inspect_runtime_bootstrap_status().database_status == "ready"


@pytest.mark.parametrize("alteration, expected_error", [
    ("identity", "DIFFERENT_DATABASE_INSTANCE"), ("other environment", "BACKUP_VALIDATION_FAILED"),
    ("schema", "BACKUP_VALIDATION_FAILED"), ("missing column", "BACKUP_VALIDATION_FAILED"),
    ("checksum", "BACKUP_VALIDATION_FAILED"),
])
def test_restore_rejects_incompatible_candidate(ledger_workspace, alteration, expected_error):
    client, paths = ledger_workspace
    snapshot = _snapshot(client)
    candidate = paths.backups / "candidate-altered.db"
    shutil.copyfile(snapshot, candidate)
    if alteration == "checksum":
        Path(f"{candidate}.meta.json").write_text(json.dumps({"sha256": "0" * 64, "environment": "production"}))
    else:
        with open_sqlite_file(candidate, mode="rw") as db:
            if alteration == "identity":
                db.execute("UPDATE store_settings SET db_instance_id = ?", (uuid.uuid4().hex,))
            elif alteration == "other environment":
                db.execute("UPDATE store_settings SET setup_mode = 'DEMO'")
            elif alteration == "schema":
                db.execute("UPDATE alembic_version SET version_num = 'unsupported'")
            else:
                db.execute("ALTER TABLE users RENAME COLUMN recovery_code_generated_at TO unsupported")
            db.commit()
    _commit_category("Original remains after rejection")
    response = _restore_http(client, candidate)
    assert response.status_code in {400, 409}, response.json()
    assert response.json()["code"] == expected_error
    assert "Original remains after rejection" in _category_names(paths.db_file)


class SimulatedPowerLoss(BaseException):
    """Stops immediately at a durable boundary without running application recovery."""


@pytest.mark.parametrize("point, replacement_expected", [
    ("candidate durable", False), ("safety durable", False), ("marker durable", False),
    ("epoch durable", False), ("replacement installed", True), ("sentinel durable", True),
    ("marker retired", True),
])
def test_restart_reconciles_each_restore_boundary(ledger_workspace, monkeypatch, point, replacement_expected):
    client, paths = ledger_workspace
    snapshot = _snapshot(client)
    _commit_category("Committed since snapshot")
    claims = read_token_claims(client.cookies.get(COOKIE))

    def interrupted_after(method, when):
        def wrapper(*args, **kwargs):
            result = method(*args, **kwargs)
            if when(*args):
                raise SimulatedPowerLoss
            return result
        return wrapper

    with monkeypatch.context() as fault:
        if point == "candidate durable":
            fault.setattr(restore_service, "_copy_durably", interrupted_after(restore_service._copy_durably, lambda source, target: target.name == ".restore-candidate.db"))
        elif point == "safety durable":
            fault.setattr(restore_service, "_save_original", interrupted_after(restore_service._save_original, lambda *args: True))
        elif point in {"marker durable", "epoch durable"}:
            file_name = "restore-pending.json" if point == "marker durable" else "session-epoch.json"
            fault.setattr(restore_service, "write_durable_json", interrupted_after(restore_service.write_durable_json, lambda file, _: file.name == file_name))
        elif point == "replacement installed":
            fault.setattr(restore_service, "replace_durably", interrupted_after(restore_service.replace_durably, lambda source, target: target == paths.db_file))
        else:
            name = "write_db_state" if point == "sentinel durable" else "_retire_marker"
            fault.setattr(restore_service, name, interrupted_after(getattr(restore_service, name), lambda *_: True))
        with pytest.raises(SimulatedPowerLoss):
            restore_service.execute_staged_atomic_restore(paths=paths, environment="production", backup_file=snapshot, actor=claims)

    reset_engine()
    with own_ledger(paths, "production"):
        assert sqlite_bootstrap.inspect_runtime_bootstrap_status().database_status == "ready"
    assert not (paths.config / "restore-pending.json").exists()
    assert ("Committed since snapshot" in _category_names(paths.db_file)) is not replacement_expected
    if point != "candidate durable":
        safety = next(paths.backups.glob("*-pre_restore-*.db"))
        assert "Committed since snapshot" in _category_names(safety)
        inspect_ledger(safety, immutable=True)


def test_interrupted_replace_never_attaches_stale_sidecars(ledger_workspace, monkeypatch):
    client, paths = ledger_workspace
    snapshot = _snapshot(client)
    _commit_category("Live original")
    claims = read_token_claims(client.cookies.get(COOKIE))
    real_replace = restore_service.replace_durably

    def interrupt(source: Path, target: Path):
        real_replace(source, target)
        if target == paths.db_file:
            raise SimulatedPowerLoss

    with monkeypatch.context() as fault:
        fault.setattr(restore_service, "replace_durably", interrupt)
        with pytest.raises(SimulatedPowerLoss):
            restore_service.execute_staged_atomic_restore(paths=paths, environment="production", backup_file=snapshot, actor=claims)
    for suffix in ("-wal", "-shm"):
        Path(f"{paths.db_file}{suffix}").write_bytes(b"orphaned sidecar fixture")
    state = sqlite_bootstrap.inspect_runtime_bootstrap_status()
    assert state.database_status == "recovery_required"
    assert state.error_code == "RESTORE_RECOVERY_REQUIRED"
    assert len(sqlite_sidecars(paths.db_file)) == 2
    safety = next(paths.backups.glob("*-pre_restore-*.db"))
    assert "Live original" in _category_names(safety)


def test_active_sqlite_writer_wal_is_preserved_and_checkpointed_before_retry(ledger_workspace):
    client, paths = ledger_workspace
    snapshot = _snapshot(client)
    with closing(sqlite3.connect(paths.db_file)) as writer:
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("BEGIN IMMEDIATE")
        writer.execute("INSERT INTO categories (id, name, created_at) VALUES (?, ?, CURRENT_TIMESTAMP)",
                       (uuid.uuid4().hex, "External writer record"))
        rejected = _restore_http(client, snapshot)
        assert rejected.status_code == 409, rejected.json()
        assert rejected.json()["code"] == "LEDGER_IN_USE"
        assert sqlite_sidecars(paths.db_file)
        writer.commit()
    restored = _restore_http(client, snapshot)
    assert restored.status_code == 200, restored.json()
    assert not sqlite_sidecars(paths.db_file)


@pytest.mark.parametrize("timeout", [False, True])
def test_drain_excludes_new_operations_and_concurrent_restore(ledger_workspace, timeout):
    client, paths = ledger_workspace
    snapshot = _snapshot(client)
    actor = read_token_claims(client.cookies.get(COOKIE))
    started, commit = threading.Event(), threading.Event()

    def hold_write():
        with request_db_session() as db:
            def perform(tx: Session):
                _add_category(tx, "Business transaction in progress")
                tx.flush()
                started.set()
                assert commit.wait(8)
            run_in_write_transaction(db, perform)

    with own_ledger(paths, "production") as owner, ThreadPoolExecutor(max_workers=2) as threads:
        writer = threads.submit(hold_write)
        try:
            assert started.wait(3)
            if timeout:
                with pytest.raises(ApiError) as error:
                    restore_service.execute_staged_atomic_restore(
                        paths=paths, environment="production", backup_file=snapshot, actor=actor,
                        ownership=owner, drain_timeout_seconds=0.05,
                    )
                assert error.value.code == "DRAIN_TIMEOUT"
                assert not is_maintenance_mode()
            else:
                app.state.ledger_ownership = owner
                restoration = threads.submit(_restore_http, client, snapshot)
                deadline = time.monotonic() + 3
                while not is_maintenance_mode() and time.monotonic() < deadline:
                    commit.wait(0.01)
                assert is_maintenance_mode()
                assert client.get("/api/categories", headers=HEADERS).status_code == 503
                assert _restore_http(client, snapshot).status_code == 503
        finally:
            commit.set()
        writer.result(timeout=6)
        if not timeout:
            try:
                restored = restoration.result(timeout=6)
                assert restored.status_code == 200, restored.json()
                assert "Business transaction in progress" in _category_names(Path(restored.json()["safetyBackupPath"]))
            finally:
                app.state.ledger_ownership = None
        else:
            assert client.get("/api/categories", headers=HEADERS).status_code == 200
            assert "Business transaction in progress" in _category_names(paths.db_file)
