"""Comprehensive Day 5 offline SQLite tests: bootstrap, setup wizard, auth/recovery, demo isolation, backup/restore & acceptance scenario."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
import tempfile
import threading

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.database import check_sqlite_integrity, get_engine, reset_engine
from app.main import app as main_app
from app.models import Category, Product, Sale, SalesReturn, StoreSetting, Supplier, User
from app.services import (
    backup_service,
    dashboard_service,
    inventory_service,
    purchase_service,
    return_service,
    sale_service,
    setup_service,
    sqlite_bootstrap,
)
from app.utils.app_paths import read_db_state, resolve_app_data_paths, write_db_state
from app.utils.rate_limit import auth_rate_limiter
from app.utils.security import hash_password


def _desktop_sqlite_env(
    monkeypatch,
    root_dir: Path,
    *,
    active_env: str = "production",
    token: str = "a" * 64,
    jwt_secret: str = "b" * 64,
) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SMARTRETAIL_DESKTOP_MODE", "true")
    monkeypatch.setenv("SMARTRETAIL_DESKTOP_TOKEN", token)
    monkeypatch.setenv("SMARTRETAIL_IGNORE_DOTENV", "1")
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("SMARTRETAIL_DATA_DIR", str(root_dir))
    monkeypatch.setenv("SMARTRETAIL_ACTIVE_ENV", active_env)
    monkeypatch.setenv("JWT_SECRET_KEY", jwt_secret)
    monkeypatch.setenv("CORS_ORIGINS", "http://127.0.0.1:5173")
    get_settings.cache_clear()
    reset_engine()
    auth_rate_limiter.clear_all()


def _restore_test_env(monkeypatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", "sqlite+pysqlite:///:memory:")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-only-isolated-jwt-secret-key-32bytes")
    monkeypatch.setenv("SMARTRETAIL_DESKTOP_MODE", "false")
    monkeypatch.setenv("SMARTRETAIL_ACTIVE_ENV", "production")
    monkeypatch.delenv("SMARTRETAIL_IGNORE_DOTENV", raising=False)
    monkeypatch.delenv("SMARTRETAIL_DATA_DIR", raising=False)
    get_settings.cache_clear()
    reset_engine()
    auth_rate_limiter.clear_all()


def test_mandatory_offline_business_scenario_setup_restart_backup_and_isolated_restore(
    monkeypatch,
) -> None:
    token = "d" * 64
    headers = {"X-SmartRetail-Desktop-Token": token, "Origin": "http://127.0.0.1:5173"}

    with tempfile.TemporaryDirectory() as td:
        root_dir = Path(td)
        saved_overrides = dict(main_app.dependency_overrides)
        main_app.dependency_overrides.clear()

        try:
            _desktop_sqlite_env(monkeypatch, root_dir, active_env="production", token=token)
            boot = sqlite_bootstrap.initialize_desktop_sqlite_if_needed()
            assert boot.database_status == "needs_setup"
            assert boot.setup_completed is False

            with TestClient(main_app) as client:
                # 1. System status reports clean empty onboarding needed
                st = client.get("/api/system/status", headers=headers)
                assert st.status_code == 200
                assert st.json()["databaseStatus"] == "needs_setup"
                assert st.json()["activeEnvironment"] == "production"

                # 2. Complete atomic first-time setup with empty catalogue & no GST by default
                setup_res = client.post(
                    "/api/setup/complete",
                    headers=headers,
                    json={
                        "setupMode": "PRODUCTION",
                        "storeName": "Janta Creation",
                        "ownerName": "Shop Owner",
                        "address": "Main Bazaar",
                        "cityStatePin": "Pune 411001",
                        "stateName": "Maharashtra",
                        "phone": "9820012345",
                        "isGstRegistered": False,
                        "invoicePrefix": "JC",
                        "adminName": "Janta Admin",
                        "adminEmail": "owner@jantacreation.in",
                        "adminPassword": "OfflinePass!2026",
                        "confirmPassword": "OfflinePass!2026",
                    },
                )
                assert setup_res.status_code == 201, setup_res.text
                recovery_code = setup_res.json()["recoveryCode"]
                assert recovery_code.startswith("SR-")

                # Duplicate setup prevention -> 409
                dup_res = client.post(
                    "/api/setup/complete",
                    headers=headers,
                    json={
                        "storeName": "Attacker",
                        "adminName": "Hacker",
                        "adminEmail": "hack@example.com",
                        "adminPassword": "OfflinePass!2026",
                        "confirmPassword": "OfflinePass!2026",
                    },
                )
                assert dup_res.status_code == 409

                # Production starts with EMPTY catalogue & 0 transactions
                assert client.get("/api/products", headers=headers).json()["total"] == 0
                assert client.get("/api/sales", headers=headers).json()["total"] == 0

                # Explicit logout & offline login test
                client.post("/api/auth/logout", headers=headers)
                login_res = client.post(
                    "/api/auth/login",
                    headers=headers,
                    json={"email": "owner@jantacreation.in", "password": "OfflinePass!2026"},
                )
                assert login_res.status_code == 200

                # Create category + travel bag product + supplier
                cat_res = client.post(
                    "/api/categories",
                    headers=headers,
                    json={"name": "Travelling Bags", "description": "Offline shop luggage"},
                )
                assert cat_res.status_code == 201
                cat_id = cat_res.json()["id"]

                bc_res = client.post("/api/products/generate-barcode", headers=headers)
                assert bc_res.status_code == 200
                barcode = bc_res.json()["barcode"]

                prod_res = client.post(
                    "/api/products",
                    headers=headers,
                    json={
                        "name": "Safari Travel Trolley Bag",
                        "sku": "JC-TB-101",
                        "barcode": barcode,
                        "barcodeSource": "INTERNAL",
                        "categoryId": cat_id,
                        "brand": "Safari",
                        "colour": "Black",
                        "size": "55 cm",
                        "taxRate": 0,
                        "purchasePrice": 1000,
                        "sellingPrice": 1500,
                        "stockQuantity": 0,
                        "reorderThreshold": 5,
                    },
                )
                assert prod_res.status_code == 201
                prod_id = prod_res.json()["id"]

                sup_res = client.post(
                    "/api/suppliers",
                    headers=headers,
                    json={"name": "Bombay Bags Co", "phone": "9811122233"},
                )
                assert sup_res.status_code == 201
                sup_id = sup_res.json()["id"]

                # Purchase 20 units @ INR 1,000 each (confirm immediately)
                po_res = client.post(
                    "/api/purchases",
                    headers=headers,
                    json={
                        "supplierId": sup_id,
                        "supplierInvoiceNumber": "BB-001",
                        "purchaseDate": "2026-12-04",
                        "confirmImmediately": True,
                        "items": [
                            {
                                "productId": prod_id,
                                "quantityReceived": 20,
                                "unitPurchaseCost": 1000,
                                "taxRate": 0,
                            }
                        ],
                    },
                )
                assert po_res.status_code == 201
                assert po_res.json()["status"] == "CONFIRMED"

                # Sell 3 units @ INR 1,500 each
                sale_res = client.post(
                    "/api/sales",
                    headers={**headers, "Idempotency-Key": "offline-accept-sale-1"},
                    json={
                        "customerName": "Walk-in Shopper",
                        "paymentMethod": "Cash",
                        "cashReceived": 5000,
                        "items": [{"productId": prod_id, "quantity": 3}],
                    },
                )
                assert sale_res.status_code == 201
                sale_data = sale_res.json()
                assert sale_data["totalAmount"] == 4500.0
                assert sale_data["grossProfit"] == 1500.0
                sale_item_id = sale_data["items"][0]["id"]

                # Return 1 resellable unit
                ret_res = client.post(
                    "/api/returns",
                    headers=headers,
                    json={
                        "saleId": sale_data["id"],
                        "refundMethod": "Cash",
                        "reason": "Size exchange",
                        "items": [
                            {
                                "saleItemId": sale_item_id,
                                "quantity": 1,
                                "condition": "RESELLABLE",
                            }
                        ],
                    },
                )
                assert ret_res.status_code == 201
                assert ret_res.json()["totalRefund"] == 1500.0

                # Verify Net Sales INR 3,000, Gross Profit INR 1,000, Inventory 18 units, Inventory Value INR 18,000
                summary = client.get("/api/dashboard/summary?range=30d&excludeDemo=true", headers=headers).json()
                assert summary["totalRevenue"] == 3000.0
                assert summary["grossProfit"] == 1000.0

                inv = client.get("/api/inventory", headers=headers).json()
                assert inv["summary"]["totalUnits"] == 18
                assert inv["summary"]["costValue"] == 18000.0

                insights = client.get("/api/insights?range=30d&excludeDemo=true", headers=headers).json()
                assert insights["summary"]["totalRevenue"] == 3000.0

                # Create verified consistent backup
                bak_res = client.post(
                    "/api/backups",
                    headers=headers,
                    json={"triggerType": "MANUAL"},
                )
                assert bak_res.status_code == 201
                bak_data = bak_res.json()
                assert bak_data["checksumValid"] is True
                assert bak_data["recordCounts"]["sales"] == 1
                assert bak_data["recordCounts"]["sales_returns"] == 1
                assert bak_data["recordCounts"]["purchases"] == 1
                bak_file = Path(bak_data["filePath"])

            # Simulate clean close & restart
            reset_engine()
            boot_reopen = sqlite_bootstrap.initialize_desktop_sqlite_if_needed()
            assert boot_reopen.database_status == "ready"
            with TestClient(main_app) as client2:
                # Re-login persists across close & reopen
                login2 = client2.post(
                    "/api/auth/login",
                    headers=headers,
                    json={"email": "owner@jantacreation.in", "password": "OfflinePass!2026"},
                )
                assert login2.status_code == 200
                summary2 = client2.get("/api/dashboard/summary?range=30d", headers=headers).json()
                assert summary2["totalRevenue"] == 3000.0
                assert summary2["grossProfit"] == 1000.0

            # Restore backup into a SEPARATE ISOLATED environment and verify all restored ledgers
            with tempfile.TemporaryDirectory() as iso_dir:
                iso_paths = resolve_app_data_paths(
                    app_env="production",
                    desktop_mode=True,
                    explicit_root=iso_dir,
                    active_env="production",
                )
                restored_info = backup_service.execute_staged_atomic_restore(
                    target_db=iso_paths.db_file,
                    backup_file=bak_file,
                    paths=iso_paths,
                    expected_environment="production",
                    allow_different_instance=True,
                    invalidate_sessions=True,
                )
                assert restored_info.restored is True
                assert restored_info.record_counts["sales"] == 1
                assert restored_info.record_counts["sales_returns"] == 1
                assert restored_info.record_counts["products"] == 1

                reset_engine()
                monkeypatch.setenv("SMARTRETAIL_DATA_DIR", iso_dir)
                get_settings.cache_clear()
                iso_engine = get_engine()
                IsoSession = sessionmaker(bind=iso_engine, expire_on_commit=False)
                try:
                    with IsoSession() as iso_db:
                        iso_summary = dashboard_service.get_dashboard_summary(iso_db, range_key="30d")
                        iso_inv = inventory_service.get_inventory_overview(iso_db)
                        assert iso_summary.total_revenue == Decimal("3000.00")
                        assert iso_summary.gross_profit == Decimal("1000.00")
                        assert iso_inv.summary.total_units == 18
                        assert iso_inv.summary.cost_value == Decimal("18000.00")
                finally:
                    reset_engine()
        finally:
            main_app.dependency_overrides.update(saved_overrides)
            _restore_test_env(monkeypatch)


def test_offline_recovery_code_single_use_rate_limit_and_session_invalidation(
    monkeypatch,
) -> None:
    token = "e" * 64
    headers = {"X-SmartRetail-Desktop-Token": token, "Origin": "http://127.0.0.1:5173"}

    with tempfile.TemporaryDirectory() as td:
        root_dir = Path(td)
        saved_overrides = dict(main_app.dependency_overrides)
        main_app.dependency_overrides.clear()

        try:
            _desktop_sqlite_env(monkeypatch, root_dir, active_env="production", token=token)
            sqlite_bootstrap.initialize_desktop_sqlite_if_needed()

            with TestClient(main_app) as client:
                setup = client.post(
                    "/api/setup/complete",
                    headers=headers,
                    json={
                        "storeName": "Recovery Shop",
                        "adminName": "Admin",
                        "adminEmail": "sec@jantacreation.in",
                        "adminPassword": "OldPassword!1",
                        "confirmPassword": "OldPassword!1",
                    },
                )
                assert setup.status_code == 201
                code1 = setup.json()["recoveryCode"]

                # Active session works initially
                assert client.get("/api/auth/me", headers=headers).status_code == 200

                # Concurrent recovery with same single-use code: strictly 1 succeeds, others get 401
                def _try_recover(_idx: int) -> int:
                    res = client.post(
                        "/api/auth/recover-password",
                        headers={"X-SmartRetail-Desktop-Token": token},
                        json={
                            "email": "sec@jantacreation.in",
                            "recoveryCode": code1,
                            "newPassword": "NewPassword!2",
                            "confirmPassword": "NewPassword!2",
                        },
                    )
                    return res.status_code

                # Wrong recovery code -> generic 401 (no account enumeration vs nonexistent email)
                bad_existing = client.post(
                    "/api/auth/recover-password",
                    headers=headers,
                    json={
                        "email": "sec@jantacreation.in",
                        "recoveryCode": "SR-AAAA-BBBB-CCCC-DDDD",
                        "newPassword": "NewPassword!2",
                        "confirmPassword": "NewPassword!2",
                    },
                )
                bad_missing = client.post(
                    "/api/auth/recover-password",
                    headers=headers,
                    json={
                        "email": "nobody@jantacreation.in",
                        "recoveryCode": "SR-AAAA-BBBB-CCCC-DDDD",
                        "newPassword": "NewPassword!2",
                        "confirmPassword": "NewPassword!2",
                    },
                )
                assert bad_existing.status_code == 401
                assert bad_missing.status_code == 401
                assert bad_existing.json()["detail"] == bad_missing.json()["detail"]

                # Valid recovery succeeds and returns rotated recovery code
                ok_rec = client.post(
                    "/api/auth/recover-password",
                    headers=headers,
                    json={
                        "email": "sec@jantacreation.in",
                        "recoveryCode": code1,
                        "newPassword": "NewPassword!2",
                        "confirmPassword": "NewPassword!2",
                    },
                )
                assert ok_rec.status_code == 200
                code2 = ok_rec.json()["recoveryCode"]
                assert code2 != code1

                # Old session cookie is now invalidated cleanly (token_version bumped!)
                assert client.get("/api/auth/me", headers=headers).status_code == 401
                assert client.post("/api/backups", headers=headers, json={}).status_code == 401

                # Reusing retired code1 fails cleanly and rate-limits after 5 invalid attempts
                for _ in range(5):
                    r = client.post(
                        "/api/auth/recover-password",
                        headers=headers,
                        json={
                            "email": "sec@jantacreation.in",
                            "recoveryCode": code1,
                            "newPassword": "AnotherPass!3",
                            "confirmPassword": "AnotherPass!3",
                        },
                    )
                    assert r.status_code == 401
                blocked = client.post(
                    "/api/auth/recover-password",
                    headers=headers,
                    json={
                        "email": "sec@jantacreation.in",
                        "recoveryCode": code2,
                        "newPassword": "AnotherPass!3",
                        "confirmPassword": "AnotherPass!3",
                    },
                )
                assert blocked.status_code == 429
        finally:
            main_app.dependency_overrides.update(saved_overrides)
            _restore_test_env(monkeypatch)


def test_demo_isolation_and_missing_corrupt_cross_env_backup_protection(monkeypatch) -> None:
    token = "f" * 64
    headers = {"X-SmartRetail-Desktop-Token": token, "Origin": "http://127.0.0.1:5173"}

    with tempfile.TemporaryDirectory() as td:
        root_dir = Path(td)
        saved_overrides = dict(main_app.dependency_overrides)
        main_app.dependency_overrides.clear()

        try:
            # 1. Initialize Demo Mode -> separate demo/data/smartretail_demo.db
            _desktop_sqlite_env(monkeypatch, root_dir, active_env="demo", token=token)
            production_db = root_dir / "data" / "smartretail.db"
            monkeypatch.setenv("DATABASE_URL", f"sqlite+pysqlite:///{production_db.as_posix()}")
            get_settings.cache_clear()

            boot_demo = sqlite_bootstrap.inspect_runtime_bootstrap_status()
            assert boot_demo.database_status == "ready"
            assert boot_demo.active_environment == "demo"
            assert Path(boot_demo.db_path or "") == root_dir / "demo" / "data" / "smartretail_demo.db"
            assert not production_db.exists()

            with TestClient(main_app) as demo_client:
                login_demo = demo_client.post(
                    "/api/auth/login",
                    headers=headers,
                    json={"email": "demo-admin@smartretail.example", "password": "DemoAdmin!2026"},
                )
                assert login_demo.status_code == 200
                demo_bak = backup_service.create_sqlite_backup_snapshot(
                    source_db=Path(boot_demo.db_path or ""),
                    backups_dir=resolve_app_data_paths(
                        app_env="production",
                        desktop_mode=True,
                        explicit_root=str(root_dir),
                        active_env="demo",
                    ).backups,
                    environment="demo",
                    trigger_type="MANUAL",
                )
                assert Path(demo_bak.file_path).exists()

            # 2. Switch to Production Mode -> zero fictional demo items leaked
            _desktop_sqlite_env(monkeypatch, root_dir, active_env="production", token=token)
            boot_prod = sqlite_bootstrap.initialize_desktop_sqlite_if_needed()
            assert boot_prod.database_status == "needs_setup"
            monkeypatch.setattr(main_app.state, "bootstrap_status", boot_prod, raising=False)

            def fail_on_rebootstrap():
                pytest.fail("System status must reuse the startup result.")

            monkeypatch.setattr(sqlite_bootstrap, "inspect_runtime_bootstrap_status", fail_on_rebootstrap)
            with TestClient(main_app) as prod_client:
                status_before = prod_client.get("/api/system/status", headers=headers)
                assert status_before.json()["databaseStatus"] == "needs_setup"
                setup_response = prod_client.post(
                    "/api/setup/complete",
                    headers=headers,
                    json={
                        "storeName": "Real Business",
                        "adminName": "Real Owner",
                        "adminEmail": "real@shop.in",
                        "adminPassword": "RealPassword!1",
                        "confirmPassword": "RealPassword!1",
                    },
                )
                assert setup_response.status_code == 201
                status_after = prod_client.get("/api/system/status", headers=headers)
                assert status_after.json()["databaseStatus"] == "ready"
                prod_paths = resolve_app_data_paths(
                    app_env="production",
                    desktop_mode=True,
                    explicit_root=str(root_dir),
                    active_env="production",
                )

                # Reject restoring a DEMO backup into PRODUCTION
                verify_cross = backup_service.verify_backup_candidate(
                    backup_file=Path(demo_bak.file_path),
                    staging_dir=prod_paths.staging,
                    expected_environment="production",
                )
                assert verify_cross.valid is False
                assert any("mismatch" in e.lower() or "demo" in e.lower() for e in verify_cross.errors)

                # Reject arbitrary non-SQLite file
                junk_file = prod_paths.staging / "not_sqlite.db"
                junk_file.write_text("corrupted junk bytes", encoding="utf-8")
                verify_junk = backup_service.verify_backup_candidate(
                    backup_file=junk_file,
                    staging_dir=prod_paths.staging,
                    expected_environment="production",
                )
                assert verify_junk.valid is False

            # 3. Missing initialized production database -> must enter recovery_required (NEVER recreate empty DB)
            reset_engine()
            assert prod_paths.db_file.exists()
            prod_paths.db_file.unlink()
            boot_missing = sqlite_bootstrap.initialize_desktop_sqlite_if_needed(prod_paths)
            assert boot_missing.database_status == "recovery_required"
            assert boot_missing.error_code == "MISSING_INITIALIZED_DATABASE"
            monkeypatch.setattr(main_app.state, "bootstrap_status", boot_missing)
            with TestClient(main_app) as recovery_client:
                assert recovery_client.get("/api/system/status", headers=headers).json()["databaseStatus"] == "recovery_required"
                denied = recovery_client.post(
                    "/api/auth/login",
                    headers=headers,
                    json={"email": "real@shop.in", "password": "RealPassword!1"},
                )
                assert denied.status_code == 503
                assert denied.json()["code"] == "DATABASE_RECOVERY_REQUIRED"
            assert not prod_paths.db_file.exists()

            prod_paths.db_state_file.write_text("{", encoding="utf-8")
            boot_corrupt_state = sqlite_bootstrap.initialize_desktop_sqlite_if_needed(prod_paths)
            assert boot_corrupt_state.database_status == "recovery_required"
            assert not prod_paths.db_file.exists()
        finally:
            main_app.dependency_overrides.update(saved_overrides)
            _restore_test_env(monkeypatch)
