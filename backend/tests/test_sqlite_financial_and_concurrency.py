"""File-backed SQLite migration, exact minor-unit financial precision & multi-connection concurrency tests."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
import sqlite3
import tempfile
import threading
import uuid

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import sessionmaker

from app.database import check_sqlite_integrity, create_app_engine, run_in_write_transaction
from app.models import (
    Category,
    Product,
    Purchase,
    PurchaseItem,
    Sale,
    SaleItem,
    SalesReturn,
    StockMovement,
    StoreSetting,
    Supplier,
    User,
)
from app.schemas.inventory import InventoryAdjustRequest
from app.schemas.purchase import PurchaseCreateRequest, PurchaseItemInput
from app.schemas.sale import SaleCreateRequest, SaleItemInput
from app.schemas.sales_return import ReturnItemInput, SalesReturnCreateRequest
from app.services import (
    counter_service,
    dashboard_service,
    insights_service,
    inventory_service,
    purchase_service,
    return_service,
    sale_service,
)
from app.utils.errors import ApiError
from app.utils.money import (
    ExactMoney,
    raw_sum_money,
    sum_money_to_decimal,
    to_exact_decimal,
)
from app.utils.security import hash_password

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _run_alembic_upgrade(db_path: Path, revision: str = "head") -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite+pysqlite:///{db_path.as_posix()}")
    command.upgrade(cfg, revision)


def test_sqlite_migration_from_0004_converts_rupees_to_integers_once_without_double_scaling() -> None:
    with tempfile.TemporaryDirectory() as td:
        db_file = Path(td) / "upgrade_0004.db"
        _run_alembic_upgrade(db_file, "0004_day3_p1_operations")

        # Seed realistic Day 3 rupee & tax_rate rows into the 0004 SQLite schema before upgrading to 0005
        conn = sqlite3.connect(str(db_file))
        cat_id = uuid.uuid4().hex
        prod_id = uuid.uuid4().hex
        admin_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            "INSERT INTO users (id, name, email, password_hash, role, is_active, is_demo, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, 'admin', 1, 0, ?, ?)",
            (admin_id, "Admin", "owner@jantacreation.local", "hash", now, now),
        )
        conn.execute(
            "INSERT INTO categories (id, name, description, created_at) VALUES (?, 'Travel', 'Bags', ?)",
            (cat_id, now),
        )
        conn.execute(
            """
            INSERT INTO products (
                id, name, sku, barcode, barcode_source, category_id, brand, colour, size,
                hsn_code, tax_rate, tax_mode_override, image_url,
                purchase_price, selling_price, stock_quantity, reorder_threshold,
                is_active, is_demo, created_at, updated_at
            ) VALUES (
                ?, 'Upgrade Cabin Bag', 'UPG-01', '8901234560011', 'MANUFACTURER', ?,
                'Sky', 'Black', '55cm', '4202', 18.50, 'EXCLUSIVE', NULL,
                1234.56, 2499.99, 10, 3, 1, 0, ?, ?
            )
            """,
            (prod_id, cat_id, now, now),
        )
        conn.commit()
        conn.close()

        # Upgrade 0004 -> 0005 AND verify re-running upgrade head is a safe no-op
        _run_alembic_upgrade(db_file, "head")
        _run_alembic_upgrade(db_file, "head")

        ok, errs = check_sqlite_integrity(db_file)
        assert ok is True, errs

        verify_conn = sqlite3.connect(str(db_file))
        raw_row = verify_conn.execute(
            "SELECT purchase_price, typeof(purchase_price), purchase_price_exact, typeof(purchase_price_exact), "
            "selling_price, typeof(selling_price), tax_rate, typeof(tax_rate) FROM products WHERE id = ?",
            (prod_id,),
        ).one() if False else verify_conn.execute(
            "SELECT purchase_price, typeof(purchase_price), purchase_price_exact, typeof(purchase_price_exact), "
            "selling_price, typeof(selling_price), tax_rate, typeof(tax_rate) FROM products WHERE id = ?",
            (prod_id,),
        ).fetchone()
        assert raw_row == (123456, "integer", 12345600, "integer", 249999, "integer", 1850, "integer")

        setup_completed = verify_conn.execute(
            "SELECT setup_completed FROM store_settings WHERE singleton_key = 1"
        ).fetchone()
        assert setup_completed == (1,)
        verify_conn.close()

        # Verify ORM reads back exact Decimals once (no double scaling)
        engine = create_app_engine(f"sqlite+pysqlite:///{db_file.as_posix()}")
        try:
            SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
            with SessionLocal() as db:
                prod = db.scalar(select(Product).where(Product.sku == "UPG-01"))
                assert prod is not None
                assert prod.purchase_price == Decimal("1234.56")
                assert prod.purchase_price_exact == Decimal("1234.5600")
                assert prod.selling_price == Decimal("2499.99")
                assert prod.tax_rate == Decimal("18.50")
        finally:
            engine.dispose()


def test_monetary_precision_overflow_float_rejection_and_fractional_wac_edges() -> None:
    with pytest.raises(TypeError):
        to_exact_decimal(12.34)  # type: ignore[arg-type]

    with pytest.raises(ValueError):
        to_exact_decimal("1000000000.00", min_value=Decimal("0.00"), max_value=Decimal("999999999.99"))

    with tempfile.TemporaryDirectory() as td:
        db_file = Path(td) / "precision_edge.db"
        _run_alembic_upgrade(db_file, "head")
        engine = create_app_engine(f"sqlite+pysqlite:///{db_file.as_posix()}")
        try:
            SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
            with SessionLocal() as db:
                admin = User(
                    name="Owner",
                    email="owner@test.local",
                    password_hash=hash_password("StrongPass123!"),
                    role="admin",
                )
                cat = Category(name="Luggage", description="Bags")
                sup = Supplier(name="VIP Distributor")
                db.add_all([admin, cat, sup])
                db.flush()

                # Turn on GST for inclusive/exclusive + discount edge verification
                store = db.scalar(select(StoreSetting).where(StoreSetting.singleton_key == 1))
                assert store is not None
                store.is_gst_registered = True
                store.setup_completed = True

                # 1-paise item & large qty + fractional WAC test product
                p_penny = Product(
                    name="Shagun Tag 1p",
                    sku="PENNY-01",
                    barcode="JC-PENNY01",
                    category_id=cat.id,
                    brand="JC",
                    colour="Gold",
                    size="Mini",
                    tax_rate=Decimal("12.00"),
                    purchase_price=Decimal("0.01"),
                    purchase_price_exact=Decimal("0.0100"),
                    selling_price=Decimal("0.02"),
                    stock_quantity=10000,
                    reorder_threshold=10,
                )
                p_wac = Product(
                    name="Trolley Fractional WAC",
                    sku="WAC-01",
                    barcode="JC-WAC01",
                    category_id=cat.id,
                    brand="Skybags",
                    colour="Blue",
                    size="Large",
                    tax_rate=Decimal("18.00"),
                    purchase_price=Decimal("100.00"),
                    purchase_price_exact=Decimal("100.0000"),
                    selling_price=Decimal("1500.00"),
                    stock_quantity=2,
                    reorder_threshold=2,
                )
                db.add_all([p_penny, p_wac])
                db.commit()

                # Purchase #1: 1 unit @ 100.50 -> exact WAC = (200 + 100.50) / 3 = 100.1667
                po1 = purchase_service.create_purchase(
                    db,
                    PurchaseCreateRequest(
                        supplier_id=sup.id,
                        supplier_invoice_number="INV-W1",
                        purchase_date=date(2026, 12, 4),
                        confirm_immediately=True,
                        items=[
                            PurchaseItemInput(
                                product_id=p_wac.id,
                                quantity_received=1,
                                unit_purchase_cost=Decimal("100.50"),
                                tax_rate=Decimal("18.00"),
                            )
                        ],
                    ),
                    admin,
                )
                assert po1.status == "CONFIRMED"
                refreshed = db.get(Product, p_wac.id, populate_existing=True)
                assert refreshed is not None
                assert refreshed.purchase_price_exact == Decimal("100.1667")
                assert refreshed.purchase_price == Decimal("100.17")

                # Large quantity checkout of 1-paise item (1000 * 0.02 = 20.00, plus 18% vs 12% tax & discount)
                sale = sale_service.create_sale_checkout(
                    db,
                    SaleCreateRequest(
                        customer_name="Bulk Buyer",
                        payment_method="Cash",
                        discount_mode="AMOUNT",
                        extra_discount_amount=Decimal("0.01"),
                        items=[
                            SaleItemInput(product_id=p_penny.id, quantity=1000),
                            SaleItemInput(product_id=p_wac.id, quantity=2),
                        ],
                    ),
                    admin,
                )
                assert sale.total_amount > Decimal("3000.00")

                # Partial returns: 1 unit + 1 unit -> cumulative refund must equal net + tax of line
                wac_line = next(i for i in sale.items if i.product_id == p_wac.id)
                ret1 = return_service.create_sales_return(
                    db,
                    SalesReturnCreateRequest(
                        sale_id=sale.id,
                        refund_method="Cash",
                        reason="Partial 1",
                        items=[ReturnItemInput(sale_item_id=wac_line.id, quantity=1, condition="RESELLABLE")],
                    ),
                    admin,
                )
                ret2 = return_service.create_sales_return(
                    db,
                    SalesReturnCreateRequest(
                        sale_id=sale.id,
                        refund_method="Cash",
                        reason="Partial 2",
                        items=[ReturnItemInput(sale_item_id=wac_line.id, quantity=1, condition="DAMAGED")],
                    ),
                    admin,
                )
                assert ret1.total_refund + ret2.total_refund == wac_line.line_total

                # Dashboard & insights SQL aggregations must convert minor units ONCE (no double scaling)
                summary = dashboard_service.get_dashboard_summary(db, range_key="30d")
                penny_line = next(i for i in sale.items if i.product_id == p_penny.id)
                assert summary.total_revenue == penny_line.taxable_value
                assert summary.tax_collected == penny_line.tax_amount

                insights = insights_service.get_business_insights(db, range_key="30d", exclude_demo=True)
                assert insights.summary.total_revenue == summary.total_revenue

                # Historical cost preserved on SaleItem even after subsequent PO raises WAC
                purchase_service.create_purchase(
                    db,
                    PurchaseCreateRequest(
                        supplier_id=sup.id,
                        supplier_invoice_number="INV-W2",
                        purchase_date=date(2026, 12, 4),
                        confirm_immediately=True,
                        items=[
                            PurchaseItemInput(
                                product_id=p_wac.id,
                                quantity_received=4,
                                unit_purchase_cost=Decimal("500.00"),
                                tax_rate=Decimal("18.00"),
                            )
                        ],
                    ),
                    admin,
                )
                kept_sale = sale_service.get_sale_or_404(db, sale.id)
                kept_line = next(i for i in kept_sale.items if i.product_id == p_wac.id)
                assert kept_line.unit_cost == Decimal("100.17")
        finally:
            engine.dispose()


def test_real_file_backed_sqlite_multithread_concurrency_safety() -> None:
    """Verify BEGIN IMMEDIATE prevents overselling, duplicate invoices, barcodes, PO confirms, & over-returns."""
    with tempfile.TemporaryDirectory() as td:
        db_file = Path(td) / "concurrency.db"
        _run_alembic_upgrade(db_file, "head")
        engine = create_app_engine(f"sqlite+pysqlite:///{db_file.as_posix()}")

        try:
            SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
            with SessionLocal() as db:
                admin = User(
                    name="Admin",
                    email="conc@test.local",
                    password_hash=hash_password("AdminPass123!"),
                    role="admin",
                )
                cat = Category(name="Concurrent Bags")
                sup = Supplier(name="Concurrent Supplier")
                db.add_all([admin, cat, sup])
                db.flush()
                store = db.scalar(select(StoreSetting).where(StoreSetting.singleton_key == 1))
                assert store is not None
                store.setup_completed = True

                prod = Product(
                    name="Limited Bag",
                    sku="CONC-01",
                    barcode="JC-CONC01",
                    category_id=cat.id,
                    brand="Sky",
                    colour="Navy",
                    size="Medium",
                    purchase_price=Decimal("500.00"),
                    purchase_price_exact=Decimal("500.0000"),
                    selling_price=Decimal("900.00"),
                    stock_quantity=3,
                    reorder_threshold=1,
                )
                db.add(prod)
                db.commit()
                po = purchase_service.create_purchase(
                    db,
                    PurchaseCreateRequest(
                        supplier_id=sup.id,
                        supplier_invoice_number="INV-CONC-1",
                        purchase_date=date(2026, 12, 4),
                        confirm_immediately=False,
                        items=[
                            PurchaseItemInput(
                                product_id=prod.id,
                                quantity_received=2,
                                unit_purchase_cost=Decimal("500.00"),
                            )
                        ],
                    ),
                    admin,
                )
                admin_id = admin.id
                prod_id = prod.id
                po_id = po.id

            # 1. Concurrent purchase confirmation race: 4 independent threads -> exactly 1 succeeds, 3 conflict 409
            barrier1 = threading.Barrier(4)

            def _confirm_worker(_i: int) -> str:
                with SessionLocal() as wdb:
                    user = wdb.get(User, admin_id)
                    assert user is not None
                    barrier1.wait()
                    try:
                        purchase_service.confirm_purchase(wdb, po_id, user)
                        return "OK"
                    except ApiError as exc:
                        return exc.code

            with ThreadPoolExecutor(max_workers=4) as pool:
                po_results = list(pool.map(_confirm_worker, range(4)))
            assert po_results.count("OK") == 1
            assert po_results.count("ALREADY_CONFIRMED") == 3

            # Stock is now 3 + 2 = 5
            # 2. Concurrent checkout overselling & duplicate invoice protection: 10 threads x qty=1 -> max 5 succeed
            barrier2 = threading.Barrier(10)

            def _checkout_worker(i: int) -> str:
                with SessionLocal() as wdb:
                    user = wdb.get(User, admin_id)
                    assert user is not None
                    barrier2.wait()
                    try:
                        s = sale_service.create_sale_checkout(
                            wdb,
                            SaleCreateRequest(
                                customer_name=f"Buyer {i}",
                                payment_method="Cash",
                                items=[SaleItemInput(product_id=prod_id, quantity=1)],
                            ),
                            user,
                        )
                        return f"SALE:{s.invoice_number}"
                    except ApiError as exc:
                        return f"ERR:{exc.code}"

            with ThreadPoolExecutor(max_workers=10) as pool:
                checkout_results = list(pool.map(_checkout_worker, range(10)))

            sales_ok = [r.split(":", 1)[1] for r in checkout_results if r.startswith("SALE:")]
            stock_err = [r for r in checkout_results if r == "ERR:INSUFFICIENT_STOCK"]
            assert len(sales_ok) == 5
            assert len(stock_err) == 5
            assert len(set(sales_ok)) == 5  # Zero duplicate invoice numbers

            # 3. Concurrent barcode allocation: 8 threads -> 8 unique barcodes
            barrier3 = threading.Barrier(8)

            def _barcode_worker(_i: int) -> str:
                with SessionLocal() as wdb:
                    barrier3.wait()
                    return run_in_write_transaction(
                        wdb, lambda tx: counter_service.next_internal_barcode(tx, "JC")
                    )

            with ThreadPoolExecutor(max_workers=8) as pool:
                codes = list(pool.map(_barcode_worker, range(8)))
            assert len(set(codes)) == 8

            # 4. Concurrent over-return race on first invoice (qty=1 sold)
            with SessionLocal() as db:
                first_sale = db.scalar(
                    select(Sale).where(Sale.invoice_number == sales_ok[0])
                )
                assert first_sale is not None
                si = db.scalar(select(SaleItem).where(SaleItem.sale_id == first_sale.id))
                assert si is not None
                fs_id, si_id = first_sale.id, si.id

            barrier4 = threading.Barrier(4)

            def _return_worker(_i: int) -> str:
                with SessionLocal() as wdb:
                    user = wdb.get(User, admin_id)
                    assert user is not None
                    barrier4.wait()
                    try:
                        r = return_service.create_sales_return(
                            wdb,
                            SalesReturnCreateRequest(
                                sale_id=fs_id,
                                refund_method="Cash",
                                reason="Race test",
                                items=[ReturnItemInput(sale_item_id=si_id, quantity=1, condition="RESELLABLE")],
                            ),
                            user,
                        )
                        return f"RET:{r.return_number}"
                    except ApiError as exc:
                        return f"ERR:{exc.code}"

            with ThreadPoolExecutor(max_workers=4) as pool:
                ret_results = list(pool.map(_return_worker, range(4)))
            assert sum(1 for r in ret_results if r.startswith("RET:")) == 1
            assert sum(1 for r in ret_results if r == "ERR:EXCESSIVE_RETURN") == 3

            # Verify final DB state invariants & PRAGMA integrity
            with SessionLocal() as db:
                final_prod = db.get(Product, prod_id)
                assert final_prod is not None
                assert final_prod.stock_quantity == 1  # 5 sold -> 0, 1 resellable return -> 1
            ok, errs = check_sqlite_integrity(db_file)
            assert ok is True, errs
        finally:
            engine.dispose()
