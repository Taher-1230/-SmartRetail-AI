import hashlib
import hmac

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import reset_engine
from app.main import app as main_app
from app.utils.app_paths import resolve_app_data_paths
from desktop_entry import main as desktop_entry_main
from desktop_entry import sanitize_log_text


def test_desktop_token_middleware_and_health_hmac_proof(
    client: TestClient,
    monkeypatch,
) -> None:
    token = "a" * 64
    monkeypatch.setenv("SMARTRETAIL_DESKTOP_MODE", "true")
    monkeypatch.setenv("SMARTRETAIL_DESKTOP_TOKEN", token)
    get_settings.cache_clear()

    # Preflight OPTIONS succeeds without desktop token so CORS works cleanly
    opt_res = client.options(
        "/api/products",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert opt_res.status_code in (200, 204)

    # Missing or wrong token on /api/* or /_internal/shutdown is rejected with 403
    assert client.get("/api/products").status_code == 403
    assert (
        client.post(
            "/_internal/shutdown",
            headers={"X-SmartRetail-Desktop-Token": "wrong-token"},
        ).status_code
        == 403
    )

    # /health returns cryptographic challenge-response proof without revealing token
    nonce = "0123456789abcdef0123456789abcdef"
    health = client.get(f"/health?nonce={nonce}")
    assert health.status_code == 200
    expected_proof = hmac.new(token.encode("utf-8"), nonce.encode("utf-8"), hashlib.sha256).hexdigest()
    assert health.headers.get("x-smartretail-desktop-proof") == expected_proof
    assert token not in health.text

    # Valid desktop token STILL enforces user JWT authentication (401 without user session)
    authed_surface = client.get("/api/products", headers={"X-SmartRetail-Desktop-Token": token})
    assert authed_surface.status_code == 401

    get_settings.cache_clear()


def test_desktop_mode_fails_closed_when_token_missing(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("SMARTRETAIL_DESKTOP_MODE", "true")
    monkeypatch.setenv("SMARTRETAIL_DESKTOP_TOKEN", "short")
    get_settings.cache_clear()

    res = client.get("/api/products", headers={"X-SmartRetail-Desktop-Token": "short"})
    assert res.status_code == 503
    assert res.json()["code"] == "DESKTOP_SECURITY_UNCONFIGURED"

    get_settings.cache_clear()


def test_unconfigured_database_reports_degraded_and_blocks_api(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("SMARTRETAIL_IGNORE_DOTENV", "1")
    monkeypatch.setenv("SMARTRETAIL_DESKTOP_MODE", "false")
    get_settings.cache_clear()
    reset_engine()
    saved_overrides = dict(main_app.dependency_overrides)
    main_app.dependency_overrides.clear()

    try:
        with TestClient(main_app) as unconf_client:
            h = unconf_client.get("/health")
            assert h.status_code == 200
            assert h.json()["database"] == "unconfigured"
            api_res = unconf_client.get("/api/products")
            assert api_res.status_code == 503
            assert api_res.json()["code"] == "DATABASE_UNCONFIGURED"
    finally:
        main_app.dependency_overrides.update(saved_overrides)
        monkeypatch.setenv("DATABASE_URL", "sqlite+pysqlite:///:memory:")
        monkeypatch.delenv("SMARTRETAIL_IGNORE_DOTENV", raising=False)
        get_settings.cache_clear()
        reset_engine()


def test_offline_setup_is_unavailable_in_web_mode(client: TestClient) -> None:
    response = client.post(
        "/api/setup/complete",
        json={
            "storeName": "Test Store",
            "adminName": "Test Owner",
            "adminEmail": "owner@smartretail.example",
            "adminPassword": "TestOnly!2026",
            "confirmPassword": "TestOnly!2026",
        },
    )
    assert response.status_code == 404
    assert response.json()["code"] == "SETUP_UNAVAILABLE"


def test_desktop_entry_rejects_non_loopback_and_sanitizes_logs(monkeypatch) -> None:
    assert desktop_entry_main(["--host", "0.0.0.0", "--port", "8000"]) == 2

    monkeypatch.setenv("SMARTRETAIL_DESKTOP_MODE", "1")
    monkeypatch.setenv("SMARTRETAIL_DESKTOP_TOKEN", "short")
    monkeypatch.setenv("JWT_SECRET_KEY", "x" * 64)
    assert desktop_entry_main(["--host", "127.0.0.1", "--port", "8123"]) == 2

    noisy = (
        "Failed connect postgresql+psycopg://user:supersecret@aws-1-ap-northeast-2.pooler.supabase.com:5432/postgres "
        "Bearer eyJhbGciOiJIUzI1NiJ9.abc smartretail_access_token=tok123; "
        "X-SmartRetail-Desktop-Token: secretlaunchtoken"
    )
    scrubbed = sanitize_log_text(noisy)
    assert "supersecret" not in scrubbed
    assert "eyJhbGci" not in scrubbed
    assert "tok123" not in scrubbed
    assert "secretlaunchtoken" not in scrubbed


def test_app_data_paths_separate_dev_test_and_installed(tmp_path, monkeypatch, db_session: Session) -> None:
    assert db_session.is_active
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "LocalAppData"))
    dev_paths = resolve_app_data_paths(app_env="development", desktop_mode=True, explicit_root="")
    test_paths = resolve_app_data_paths(app_env="test", desktop_mode=True, explicit_root="")
    app_paths = resolve_app_data_paths(app_env="production", desktop_mode=True, explicit_root="")
    assert dev_paths.root != test_paths.root != app_paths.root
    assert app_paths.root.name == "app"
    assert test_paths.root.name == "test"
    assert dev_paths.root.name == "dev"
    assert (app_paths.data).is_dir()

    custom = resolve_app_data_paths(explicit_root=str(tmp_path / "sr_custom"))
    assert (custom.data).is_dir()
    assert (custom.backups).is_dir()
    assert (custom.logs).is_dir()


def test_business_insights_real_analytics_employee_masking_and_demo_exclusion(
    client: TestClient,
    seeded_users_and_categories: dict,
) -> None:
    cat_bags = seeded_users_and_categories["cat_bags"]
    res_login = client.post(
        "/api/auth/login",
        json={"email": "admin@smartretail.example", "password": "AdminPass123!"},
    )
    assert res_login.status_code == 200

    low_prod = client.post(
        "/api/products",
        json={
            "name": "Weekender Duffel",
            "sku": "JC-INS-01",
            "barcode": "JC-910001",
            "barcodeSource": "INTERNAL",
            "categoryId": str(cat_bags.id),
            "brand": "Janta",
            "colour": "Black",
            "size": "M",
            "purchasePrice": "400.00",
            "sellingPrice": "900.00",
            "stockQuantity": 4,
            "reorderThreshold": 4,
        },
    ).json()

    oos_prod = client.post(
        "/api/products",
        json={
            "name": "Bridal Potli",
            "sku": "JC-INS-02",
            "barcode": "JC-910002",
            "barcodeSource": "INTERNAL",
            "categoryId": str(cat_bags.id),
            "brand": "Janta",
            "colour": "Maroon",
            "size": "Free",
            "purchasePrice": "200.00",
            "sellingPrice": "500.00",
            "stockQuantity": 0,
            "reorderThreshold": 3,
        },
    ).json()

    # 1 real sale + 1 demo sale
    real_sale = client.post(
        "/api/sales",
        json={
            "customerName": "Real Shopper",
            "paymentMethod": "UPI",
            "isDemo": False,
            "items": [{"productId": low_prod["id"], "quantity": 1, "discountPercent": "0"}],
        },
    )
    assert real_sale.status_code == 201
    demo_sale = client.post(
        "/api/sales",
        json={
            "customerName": "Demo Record",
            "paymentMethod": "Cash",
            "isDemo": True,
            "items": [{"productId": low_prod["id"], "quantity": 1, "discountPercent": "0"}],
        },
    )
    assert demo_sale.status_code == 201

    # Default excludeDemo=true excludes demo transaction and gates slow-moving (<5 real sales)
    ins_admin = client.get("/api/insights?range=30d").json()
    assert ins_admin["excludeDemo"] is True
    assert ins_admin["actualTransactionsCount"] == 1
    assert ins_admin["demoTransactionsExcludedCount"] == 1
    assert ins_admin["hasSufficientHistory"] is False
    assert ins_admin["slowMovingProducts"] == []
    assert ins_admin["summary"]["grossProfit"] is not None
    assert len(ins_admin["lowStockProducts"]) == 1
    assert len(ins_admin["outOfStockProducts"]) == 1
    assert ins_admin["outOfStockProducts"][0]["productId"] == oos_prod["id"]
    rules = {r["ruleTriggered"] for r in ins_admin["restockRecommendations"]}
    assert "OUT_OF_STOCK" in rules and "BELOW_REORDER_THRESHOLD" in rules

    # Employee sees descriptive analytics & stock rules with gross profit strictly masked
    client.post(
        "/api/auth/login",
        json={"email": "cashier@smartretail.example", "password": "CashierPass123!"},
    )
    ins_emp = client.get("/api/insights?range=30d").json()
    assert ins_emp["summary"]["grossProfit"] is None
    assert all(pt["profit"] is None for pt in ins_emp["salesTrend"])
