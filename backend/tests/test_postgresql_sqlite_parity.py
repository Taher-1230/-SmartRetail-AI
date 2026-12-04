"""Paise-for-paise scenario against disposable file SQLite and loopback PostgreSQL."""

from argparse import Namespace
from datetime import date
from decimal import Decimal
import os
from pathlib import Path
import re

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.database import create_app_engine, get_db
from app.main import app
from app.models import User
from app.utils.business_time import business_date
from app.services import dashboard_service, inventory_service
from app.services.sqlite_bootstrap import _run_alembic_upgrade_sqlite
from app.utils.security import hash_password
from tests.test_day6_cash_and_financial_report import EXPECTED as DAY6_EXPECTED, run_financial_acceptance
from tests.pg_isolation import assert_isolated_schema_active, create_isolated_pg_schema_engine, new_temp_schema_name


def _scenario(
    session: Session, schema: str | None = None, *, day6: bool = False,
) -> tuple[Decimal, ...] | tuple[Decimal, Decimal, int, Decimal]:
    if schema:
        assert_isolated_schema_active(session, schema)
    session.add(User(
        name="Parity Admin", email="parity@smartretail.example", role="admin",
        password_hash=hash_password("ParityTestOnly!2026"),
    ))
    session.commit()
    previous = dict(app.dependency_overrides)

    def bound_session():
        if schema:
            assert_isolated_schema_active(session, schema)
        yield session

    app.dependency_overrides[get_db] = bound_session
    try:
        with TestClient(app) as client:
            def post(url: str, payload: dict, status: int = 201):
                response = client.post(url, json=payload)
                assert response.status_code == status, (url, response.status_code, response.json().get("code"))
                return response.json()

            post("/api/auth/login", {"email": "parity@smartretail.example", "password": "ParityTestOnly!2026"}, 200)
            if day6:
                return run_financial_acceptance(client, {})
            category = post("/api/categories", {"name": "Parity Bags"})
            product = post("/api/products", {
                "name": "Travel Bag", "sku": "PARITY-001", "barcode": "PARITY001", "categoryId": category["id"],
                "purchasePrice": "1000.00", "sellingPrice": "1500.00", "stockQuantity": 0, "taxRate": 0,
                "brand": "Parity", "colour": "Black", "size": "55 cm", "reorderThreshold": 5,
            })
            supplier = post("/api/suppliers", {"name": "Parity Supplier"})
            post("/api/purchases", {
                "supplierId": supplier["id"], "supplierInvoiceNumber": "PARITY001",
                "confirmImmediately": True, "purchaseDate": date.today().isoformat(),
                "items": [{"productId": product["id"], "quantityReceived": 20, "unitPurchaseCost": "1000.00", "taxRate": 0}],
            })
            sale = post("/api/sales", {
                "customerName": "Walk-in Shopper", "paymentMethod": "Cash", "cashReceived": "4500.00",
                "items": [{"productId": product["id"], "quantity": 3}],
            })
            post("/api/returns", {
                "saleId": sale["id"], "refundMethod": "Cash", "reason": "Parity scenario",
                "items": [{"saleItemId": sale["items"][0]["id"], "quantity": 1, "condition": "RESELLABLE"}],
            })
            customer = post("/api/customers", {"name": "Parity Customer", "phone": "9999900070"})
            opening = client.post("/api/finance/reconciliation", headers={"Idempotency-Key": "parity-opening"}, json={
                "customerId": customer["id"], "sourceReference": "Parity fixture",
                "reason": "Verified isolated test balance", "status": "OPENING",
                "effectiveDate": str(business_date()), "outstanding": "1000.25",
            })
            assert opening.status_code == 201, opening.json()
            amount, = session.execute(text(
                "SELECT p.amount FROM journal_postings p JOIN journal_entries e ON e.id=p.entry_id "
                "WHERE e.event_type='OPENING_BALANCE'"
            )).one()
            kind = session.get_bind().dialect.name
            assert amount == (100025 if kind == "sqlite" else Decimal("1000.25"))
            summary = dashboard_service.get_dashboard_summary(session, range_key="30d")
            stock = inventory_service.get_inventory_overview(session, include_cost=True).summary
            assert summary.gross_profit is not None and stock.cost_value is not None
            return summary.total_revenue, summary.gross_profit, stock.total_units, stock.cost_value
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


@pytest.mark.parametrize("day6", [False, True], ids=["day5", "day6-acceptance"])
def test_live_postgresql_and_sqlite_financial_parity(tmp_path, day6):
    address = os.environ.get("SMARTRETAIL_PARITY_PG_URL")
    if not address:
        pytest.skip("Requires a disposable loopback PostgreSQL test database.")
    url = make_url(address)
    assert url.drivername == "postgresql+psycopg"
    assert url.host in {"127.0.0.1", "::1"} and url.port is not None
    assert url.username == "smartretail_test"
    assert re.fullmatch(r"smartretail_parity_[0-9a-f]{12}", url.database or "")
    assert not url.query, "Only the dedicated disposable database URL is supported."

    sqlite_file = tmp_path / "parity.db"
    _run_alembic_upgrade_sqlite(sqlite_file)
    sqlite = create_app_engine(f"sqlite+pysqlite:///{sqlite_file.as_posix()}")
    try:
        with Session(sqlite, autoflush=False, expire_on_commit=False) as db:
            sqlite_result = _scenario(db, day6=day6)
            assert db.execute(text("SELECT typeof(total_amount) FROM sales")).scalar_one() == "integer"
    finally:
        sqlite.dispose()

    schema = new_temp_schema_name("tmp_parity")
    admin = create_engine(url)
    scoped = create_isolated_pg_schema_engine(address, schema)
    try:
        with admin.begin() as connection:
            assert connection.execute(text("SELECT current_database()")).scalar_one() == url.database
            assert connection.execute(text(
                "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'"
            )).scalar_one() == 0
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        with Session(scoped) as db:
            assert_isolated_schema_active(db, schema)
        backend = Path(__file__).resolve().parents[1]
        config = Config(str(backend / "alembic.ini"), cmd_opts=Namespace(x=[f"schema={schema}"]))
        config.set_main_option("script_location", str(backend / "alembic"))
        config.set_main_option("sqlalchemy.url", address.replace("%", "%%"))
        command.upgrade(config, "head")
        with Session(scoped, autoflush=False, expire_on_commit=False) as db:
            pg_result = _scenario(db, schema, day6=day6)
            assert db.execute(text("SELECT pg_typeof(total_amount)::text FROM sales")).scalar_one() == "numeric"
            protected = dict(db.execute(text(
                "SELECT tablename, rowsecurity FROM pg_tables WHERE schemaname=current_schema()"
            )).all())
            assert all(protected.get(table) for table in (
                "customers", "financial_settings", "financial_requests", "journal_entries", "journal_postings",
                "payments", "payment_allocations", "legacy_reconciliations", "cash_sessions", "expenses",
                "expense_categories", "product_price_tiers", "retail_orders", "order_items", "order_events", "order_tenders",
            ))
        with admin.connect() as connection:
            assert connection.execute(text(
                "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'"
            )).scalar_one() == 0
        expected = (tuple(Decimal(value) for value in DAY6_EXPECTED.values()) if day6 else
                    (Decimal("3000.00"), Decimal("1000.00"), 18, Decimal("18000.00")))
        assert sqlite_result == pg_result == expected
        print("PostgreSQL and SQLite exact ledger totals:", expected)
    finally:
        scoped.dispose()
        with admin.begin() as connection:
            assert connection.execute(text("SELECT current_database()")).scalar_one() == url.database
            connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        admin.dispose()
