"""Day 5 SQLite integer minor-unit migration, constraints reconciliation, setup & offline auth fields.

Revision ID: 0005_day5_sqlite_and_offline_ops
Revises: 0004_day3_p1_operations
Create Date: 2026-12-04 15:15:00

Key guarantees:
- Preserves existing PostgreSQL 0001-0004 data and adds Day 5 setup/auth/WAC/backup columns cleanly.
- On SQLite, explicitly rebuilds financial & constraint-reconciled tables inside one migration step:
  * Converts existing rupee/rate values via exact Python Decimal (never float) to 64-bit integer
    paise (x100), 4-decimal sub-paise WAC (x10_000), and tax basis points (x100).
  * Adds strict typeof(...) = 'integer' SQLite CHECK constraints so float/text drift is impossible.
  * Restores all missing SQLite CHECKs, stock_movements FKs, and partial unique indexes skipped
    by 0003/0004 PostgreSQL guards.
  * Validates PRAGMA integrity_check and PRAGMA foreign_key_check before committing.
"""
from decimal import Decimal, ROUND_HALF_UP
from typing import Sequence, Union
import uuid

from alembic import op
import sqlalchemy as sa

from app.utils.money import MAX_MONEY_ABS, MAX_TAX_RATE, MAX_WAC_ABS, MIN_TAX_RATE, to_exact_decimal

revision: str = "0005_day5_sqlite_and_offline_ops"
down_revision: Union[str, Sequence[str], None] = "0004_day3_p1_operations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SUPABASE_API_ROLES = ("anon", "authenticated")


def _to_minor_int(val: object, *, scale: int, min_val: Decimal, max_val: Decimal) -> int | None:
    if val is None:
        return None
    raw = str(val) if not isinstance(val, (Decimal, int, str)) else val
    dec = to_exact_decimal(raw, scale=scale, min_value=min_val, max_value=max_val)
    factor = Decimal(10) ** scale
    return int((dec * factor).to_integral_value(rounding=ROUND_HALF_UP))


def _norm_uuid(val: object) -> str | None:
    if val is None or str(val).strip() == "":
        return None
    return uuid.UUID(str(val).strip()).hex


def _upgrade_postgresql(bind: sa.Connection) -> None:
    op.add_column("users", sa.Column("token_version", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("users", sa.Column("recovery_code_hash", sa.String(length=255), nullable=True))
    op.add_column(
        "users", sa.Column("recovery_code_generated_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_check_constraint("ck_users_token_version_positive", "users", "token_version >= 1")

    has_admin = bool(
        bind.execute(sa.text("SELECT 1 FROM users WHERE role = 'admin' LIMIT 1")).scalar()
    )
    op.add_column(
        "store_settings",
        sa.Column("setup_completed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "store_settings",
        sa.Column("setup_mode", sa.String(length=16), nullable=False, server_default="PRODUCTION"),
    )
    op.add_column("store_settings", sa.Column("db_instance_id", sa.Uuid(), nullable=True))
    op.add_column(
        "store_settings",
        sa.Column("state_name", sa.String(length=80), nullable=False, server_default=""),
    )
    op.add_column(
        "store_settings",
        sa.Column("default_barcode_size", sa.String(length=16), nullable=False, server_default="40x25"),
    )
    op.add_column(
        "store_settings",
        sa.Column("auto_backup_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "store_settings",
        sa.Column("backup_retention_count", sa.Integer(), nullable=False, server_default="14"),
    )
    op.add_column("store_settings", sa.Column("custom_backup_dir", sa.String(length=500), nullable=True))
    op.add_column(
        "store_settings", sa.Column("last_backup_at", sa.DateTime(timezone=True), nullable=True)
    )

    rows = bind.execute(sa.text("SELECT id FROM store_settings")).all()
    for (sid,) in rows:
        bind.execute(
            sa.text(
                "UPDATE store_settings SET db_instance_id = :inst, setup_completed = :completed WHERE id = :sid"
            ),
            {"inst": str(uuid.uuid4()), "completed": has_admin, "sid": str(sid)},
        )
    op.alter_column("store_settings", "db_instance_id", nullable=False)
    op.create_check_constraint(
        "ck_store_settings_barcode_size",
        "store_settings",
        "default_barcode_size IN ('40x25', '50x25', 'A4')",
    )
    op.create_check_constraint(
        "ck_store_settings_setup_mode",
        "store_settings",
        "setup_mode IN ('PRODUCTION', 'DEMO')",
    )
    op.create_check_constraint(
        "ck_store_settings_backup_retention_range",
        "store_settings",
        "backup_retention_count >= 1 AND backup_retention_count <= 365",
    )

    op.add_column(
        "products",
        sa.Column("purchase_price_exact", sa.Numeric(precision=14, scale=4), nullable=True),
    )
    bind.execute(sa.text("UPDATE products SET purchase_price_exact = purchase_price"))
    op.create_check_constraint(
        "ck_products_purchase_exact_positive",
        "products",
        "purchase_price_exact IS NULL OR purchase_price_exact > 0",
    )


def _upgrade_sqlite(bind: sa.Connection) -> None:
    # 0001-0004 stored monetary/percentage columns as NUMERIC rupees/percent.
    # Migration 0005 converts each column once into strict INTEGER minor units with typeof() CHECKs.
    bind.execute(sa.text("PRAGMA foreign_keys = OFF"))

    try:
        # 1. Users: add token_version & recovery code fields cleanly
        op.execute(
            sa.text(
                """
                CREATE TABLE users__new (
                    id CHAR(32) NOT NULL PRIMARY KEY,
                    name VARCHAR(120) NOT NULL,
                    email VARCHAR(255) NOT NULL UNIQUE,
                    password_hash VARCHAR(255) NOT NULL,
                    role VARCHAR(32) NOT NULL,
                    is_active BOOLEAN NOT NULL,
                    is_demo BOOLEAN NOT NULL,
                    token_version INTEGER NOT NULL DEFAULT 1,
                    recovery_code_hash VARCHAR(255),
                    recovery_code_generated_at DATETIME,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL,
                    CONSTRAINT ck_users_role CHECK (role IN ('admin', 'employee')),
                    CONSTRAINT ck_users_token_version_positive CHECK (token_version >= 1)
                )
                """
            )
        )
        for row in bind.execute(sa.text("SELECT * FROM users")).mappings().all():
            r = dict(row)
            r["id"] = _norm_uuid(r["id"])
            bind.execute(
                sa.text(
                    """
                    INSERT INTO users__new (
                        id, name, email, password_hash, role, is_active, is_demo,
                        token_version, recovery_code_hash, recovery_code_generated_at,
                        created_at, updated_at
                    ) VALUES (
                        :id, :name, :email, :password_hash, :role, :is_active, :is_demo,
                        1, NULL, NULL, :created_at, :updated_at
                    )
                    """
                ),
                r,
            )
        op.execute(sa.text("DROP TABLE users"))
        op.execute(sa.text("ALTER TABLE users__new RENAME TO users"))
        op.execute(sa.text("CREATE UNIQUE INDEX ix_users_email ON users (email)"))

        has_admin = bool(
            bind.execute(sa.text("SELECT 1 FROM users WHERE role = 'admin' LIMIT 1")).scalar()
        )

        # 2. Store Settings
        op.execute(
            sa.text(
                """
                CREATE TABLE store_settings__new (
                    id CHAR(32) NOT NULL PRIMARY KEY,
                    singleton_key INTEGER NOT NULL UNIQUE DEFAULT 1,
                    setup_completed BOOLEAN NOT NULL DEFAULT 0,
                    setup_mode VARCHAR(16) NOT NULL DEFAULT 'PRODUCTION',
                    db_instance_id CHAR(32) NOT NULL,
                    store_name VARCHAR(150) NOT NULL DEFAULT 'Janta Creation',
                    owner_name VARCHAR(120) NOT NULL DEFAULT '',
                    logo_data_url TEXT,
                    address VARCHAR(300) NOT NULL DEFAULT '',
                    city_state_pin VARCHAR(150) NOT NULL DEFAULT '',
                    state_name VARCHAR(80) NOT NULL DEFAULT '',
                    phone VARCHAR(40) NOT NULL DEFAULT '',
                    email VARCHAR(255) NOT NULL DEFAULT '',
                    is_gst_registered BOOLEAN NOT NULL DEFAULT 0,
                    gstin VARCHAR(20),
                    store_state_code VARCHAR(4) NOT NULL DEFAULT '',
                    invoice_prefix VARCHAR(16) NOT NULL DEFAULT 'JC',
                    currency_code VARCHAR(8) NOT NULL DEFAULT 'INR',
                    currency_symbol VARCHAR(8) NOT NULL DEFAULT '₹',
                    tax_pricing_mode VARCHAR(16) NOT NULL DEFAULT 'EXCLUSIVE',
                    default_tax_rate INTEGER NOT NULL DEFAULT 0,
                    default_printer_format VARCHAR(16) NOT NULL DEFAULT '80MM',
                    default_barcode_size VARCHAR(16) NOT NULL DEFAULT '40x25',
                    default_reorder_threshold INTEGER NOT NULL DEFAULT 5,
                    invoice_footer VARCHAR(300) NOT NULL DEFAULT '',
                    return_policy VARCHAR(500) NOT NULL DEFAULT '',
                    auto_backup_enabled BOOLEAN NOT NULL DEFAULT 1,
                    backup_retention_count INTEGER NOT NULL DEFAULT 14,
                    custom_backup_dir VARCHAR(500),
                    last_backup_at DATETIME,
                    updated_by_id CHAR(32) REFERENCES users(id) ON DELETE SET NULL,
                    updated_at DATETIME NOT NULL,
                    CONSTRAINT ck_store_settings_singleton CHECK (singleton_key = 1),
                    CONSTRAINT ck_store_settings_tax_pricing_mode CHECK (tax_pricing_mode IN ('EXCLUSIVE', 'INCLUSIVE')),
                    CONSTRAINT ck_store_settings_tax_rate_non_negative CHECK (default_tax_rate >= 0 AND default_tax_rate <= 2800),
                    CONSTRAINT ck_store_settings_tax_rate_int CHECK (typeof(default_tax_rate) = 'integer'),
                    CONSTRAINT ck_store_settings_printer_format CHECK (default_printer_format IN ('A4', '80MM', '58MM')),
                    CONSTRAINT ck_store_settings_barcode_size CHECK (default_barcode_size IN ('40x25', '50x25', 'A4')),
                    CONSTRAINT ck_store_settings_setup_mode CHECK (setup_mode IN ('PRODUCTION', 'DEMO')),
                    CONSTRAINT ck_store_settings_threshold_non_negative CHECK (default_reorder_threshold >= 0),
                    CONSTRAINT ck_store_settings_backup_retention_range CHECK (backup_retention_count >= 1 AND backup_retention_count <= 365)
                )
                """
            )
        )
        for row in bind.execute(sa.text("SELECT * FROM store_settings")).mappings().all():
            r = dict(row)
            bind.execute(
                sa.text(
                    """
                    INSERT INTO store_settings__new (
                        id, singleton_key, setup_completed, setup_mode, db_instance_id,
                        store_name, owner_name, logo_data_url, address, city_state_pin,
                        state_name, phone, email, is_gst_registered, gstin, store_state_code,
                        invoice_prefix, currency_code, currency_symbol, tax_pricing_mode,
                        default_tax_rate, default_printer_format, default_barcode_size,
                        default_reorder_threshold, invoice_footer, return_policy,
                        auto_backup_enabled, backup_retention_count, custom_backup_dir,
                        last_backup_at, updated_by_id, updated_at
                    ) VALUES (
                        :id, :singleton_key, :setup_completed, 'PRODUCTION', :db_instance_id,
                        :store_name, :owner_name, :logo_data_url, :address, :city_state_pin,
                        '', :phone, :email, :is_gst_registered, :gstin, :store_state_code,
                        :invoice_prefix, :currency_code, :currency_symbol, :tax_pricing_mode,
                        :default_tax_rate_bp, :default_printer_format, '40x25',
                        :default_reorder_threshold, :invoice_footer, :return_policy,
                        1, 14, NULL, NULL, :updated_by_id, :updated_at
                    )
                    """
                ),
                {
                    **r,
                    "id": _norm_uuid(r["id"]),
                    "updated_by_id": _norm_uuid(r.get("updated_by_id")),
                    "setup_completed": 1 if has_admin else 0,
                    "db_instance_id": uuid.uuid4().hex,
                    "default_tax_rate_bp": _to_minor_int(
                        r["default_tax_rate"], scale=2, min_val=MIN_TAX_RATE, max_val=MAX_TAX_RATE
                    ),
                },
            )
        op.execute(sa.text("DROP TABLE store_settings"))
        op.execute(sa.text("ALTER TABLE store_settings__new RENAME TO store_settings"))

        # 3. Products (restore all CHECKs, exact integer money + 4-dec WAC sub-paise + typeof checks)
        op.execute(
            sa.text(
                """
                CREATE TABLE products__new (
                    id CHAR(32) NOT NULL PRIMARY KEY,
                    name VARCHAR(200) NOT NULL,
                    sku VARCHAR(64) NOT NULL UNIQUE,
                    barcode VARCHAR(64) NOT NULL UNIQUE,
                    barcode_source VARCHAR(16) NOT NULL DEFAULT 'INTERNAL',
                    category_id CHAR(32) NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
                    brand VARCHAR(120) NOT NULL,
                    colour VARCHAR(80) NOT NULL,
                    size VARCHAR(80) NOT NULL,
                    hsn_code VARCHAR(16),
                    tax_rate INTEGER NOT NULL DEFAULT 0,
                    tax_mode_override VARCHAR(16),
                    image_url VARCHAR(500),
                    purchase_price INTEGER NOT NULL,
                    purchase_price_exact INTEGER,
                    selling_price INTEGER NOT NULL,
                    stock_quantity INTEGER NOT NULL,
                    reorder_threshold INTEGER NOT NULL,
                    is_active BOOLEAN NOT NULL,
                    is_demo BOOLEAN NOT NULL,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL,
                    CONSTRAINT ck_products_purchase_price_positive CHECK (purchase_price > 0 AND typeof(purchase_price) = 'integer'),
                    CONSTRAINT ck_products_purchase_exact_positive CHECK (purchase_price_exact IS NULL OR (purchase_price_exact > 0 AND typeof(purchase_price_exact) = 'integer')),
                    CONSTRAINT ck_products_selling_gte_purchase CHECK (selling_price >= purchase_price AND typeof(selling_price) = 'integer'),
                    CONSTRAINT ck_products_stock_non_negative CHECK (stock_quantity >= 0),
                    CONSTRAINT ck_products_threshold_non_negative CHECK (reorder_threshold >= 0),
                    CONSTRAINT ck_products_barcode_source CHECK (barcode_source IN ('INTERNAL', 'MANUFACTURER')),
                    CONSTRAINT ck_products_tax_rate_range CHECK (tax_rate >= 0 AND tax_rate <= 2800 AND typeof(tax_rate) = 'integer'),
                    CONSTRAINT ck_products_tax_mode_override CHECK (tax_mode_override IS NULL OR tax_mode_override IN ('EXCLUSIVE', 'INCLUSIVE'))
                )
                """
            )
        )
        for row in bind.execute(sa.text("SELECT * FROM products")).mappings().all():
            r = dict(row)
            pp = _to_minor_int(r["purchase_price"], scale=2, min_val=Decimal("0.01"), max_val=MAX_MONEY_ABS)
            pp_exact = _to_minor_int(
                r["purchase_price"], scale=4, min_val=Decimal("0.0001"), max_val=MAX_WAC_ABS
            )
            sp = _to_minor_int(r["selling_price"], scale=2, min_val=Decimal("0.01"), max_val=MAX_MONEY_ABS)
            tr = _to_minor_int(r["tax_rate"], scale=2, min_val=MIN_TAX_RATE, max_val=MAX_TAX_RATE)
            bind.execute(
                sa.text(
                    """
                    INSERT INTO products__new (
                        id, name, sku, barcode, barcode_source, category_id, brand, colour, size,
                        hsn_code, tax_rate, tax_mode_override, image_url,
                        purchase_price, purchase_price_exact, selling_price,
                        stock_quantity, reorder_threshold, is_active, is_demo, created_at, updated_at
                    ) VALUES (
                        :id, :name, :sku, :barcode, :barcode_source, :category_id, :brand, :colour, :size,
                        :hsn_code, :tr, :tax_mode_override, :image_url,
                        :pp, :pp_exact, :sp,
                        :stock_quantity, :reorder_threshold, :is_active, :is_demo, :created_at, :updated_at
                    )
                    """
                ),
                {
                    **r,
                    "id": _norm_uuid(r["id"]),
                    "category_id": _norm_uuid(r["category_id"]),
                    "tr": tr,
                    "pp": pp,
                    "pp_exact": pp_exact,
                    "sp": sp,
                },
            )
        op.execute(sa.text("DROP TABLE products"))
        op.execute(sa.text("ALTER TABLE products__new RENAME TO products"))
        op.execute(sa.text("CREATE UNIQUE INDEX ix_products_barcode ON products (barcode)"))
        op.execute(sa.text("CREATE INDEX ix_products_category_id ON products (category_id)"))
        op.execute(sa.text("CREATE INDEX ix_products_is_active ON products (is_active)"))
        op.execute(sa.text("CREATE INDEX ix_products_name ON products (name)"))
        op.execute(sa.text("CREATE UNIQUE INDEX ix_products_sku ON products (sku)"))

        # 4. Sales
        op.execute(
            sa.text(
                """
                CREATE TABLE sales__new (
                    id CHAR(32) NOT NULL PRIMARY KEY,
                    invoice_number VARCHAR(40) NOT NULL UNIQUE,
                    idempotency_key VARCHAR(128) UNIQUE,
                    cashier_id CHAR(32) NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                    customer_name VARCHAR(150) NOT NULL,
                    customer_phone VARCHAR(30),
                    payment_method VARCHAR(20) NOT NULL,
                    bill_type VARCHAR(20) NOT NULL DEFAULT 'RETAIL_BILL',
                    discount_mode VARCHAR(16) NOT NULL DEFAULT 'AMOUNT',
                    extra_discount_input INTEGER NOT NULL DEFAULT 0,
                    subtotal INTEGER NOT NULL,
                    discount_total INTEGER NOT NULL,
                    taxable_amount INTEGER,
                    tax_amount INTEGER NOT NULL,
                    cgst_amount INTEGER NOT NULL DEFAULT 0,
                    sgst_amount INTEGER NOT NULL DEFAULT 0,
                    igst_amount INTEGER NOT NULL DEFAULT 0,
                    tax_supply_type VARCHAR(16) NOT NULL DEFAULT 'INTRA_STATE',
                    tax_pricing_mode_snapshot VARCHAR(16) NOT NULL DEFAULT 'EXCLUSIVE',
                    total_amount INTEGER NOT NULL,
                    gross_profit INTEGER NOT NULL,
                    cash_received INTEGER,
                    change_returned INTEGER,
                    store_name_snapshot VARCHAR(150),
                    store_owner_snapshot VARCHAR(120),
                    store_address_snapshot VARCHAR(300),
                    store_city_snapshot VARCHAR(150),
                    store_phone_snapshot VARCHAR(40),
                    store_email_snapshot VARCHAR(255),
                    store_gstin_snapshot VARCHAR(20),
                    store_gst_registered_snapshot BOOLEAN,
                    invoice_footer_snapshot VARCHAR(300),
                    return_policy_snapshot VARCHAR(500),
                    store_logo_snapshot TEXT,
                    currency_symbol_snapshot VARCHAR(8),
                    is_demo BOOLEAN NOT NULL,
                    created_at DATETIME NOT NULL,
                    CONSTRAINT ck_sales_payment_method CHECK (payment_method IN ('Cash', 'UPI', 'Card')),
                    CONSTRAINT ck_sales_subtotal_non_negative CHECK (subtotal >= 0 AND typeof(subtotal) = 'integer'),
                    CONSTRAINT ck_sales_discount_non_negative CHECK (discount_total >= 0 AND typeof(discount_total) = 'integer'),
                    CONSTRAINT ck_sales_tax_non_negative CHECK (tax_amount >= 0 AND typeof(tax_amount) = 'integer'),
                    CONSTRAINT ck_sales_total_non_negative CHECK (total_amount >= 0 AND typeof(total_amount) = 'integer'),
                    CONSTRAINT ck_sales_profit_int CHECK (typeof(gross_profit) = 'integer'),
                    CONSTRAINT ck_sales_bill_type CHECK (bill_type IN ('TAX_INVOICE', 'RETAIL_BILL', 'LEGACY_DEMO')),
                    CONSTRAINT ck_sales_discount_mode CHECK (discount_mode IN ('AMOUNT', 'PERCENT')),
                    CONSTRAINT ck_sales_tax_supply_type CHECK (tax_supply_type IN ('INTRA_STATE', 'INTER_STATE')),
                    CONSTRAINT ck_sales_cgst_non_negative CHECK (cgst_amount >= 0 AND typeof(cgst_amount) = 'integer'),
                    CONSTRAINT ck_sales_sgst_non_negative CHECK (sgst_amount >= 0 AND typeof(sgst_amount) = 'integer'),
                    CONSTRAINT ck_sales_igst_non_negative CHECK (igst_amount >= 0 AND typeof(igst_amount) = 'integer'),
                    CONSTRAINT ck_sales_cash_received_non_negative CHECK (cash_received IS NULL OR (cash_received >= 0 AND typeof(cash_received) = 'integer')),
                    CONSTRAINT ck_sales_change_returned_non_negative CHECK (change_returned IS NULL OR (change_returned >= 0 AND typeof(change_returned) = 'integer'))
                )
                """
            )
        )
        for row in bind.execute(sa.text("SELECT * FROM sales")).mappings().all():
            r = dict(row)
            params = {
                **r,
                "extra_discount_input": _to_minor_int(r["extra_discount_input"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "subtotal": _to_minor_int(r["subtotal"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "discount_total": _to_minor_int(r["discount_total"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "taxable_amount": _to_minor_int(r["taxable_amount"], scale=2, min_val=-MAX_MONEY_ABS, max_val=MAX_MONEY_ABS),
                "tax_amount": _to_minor_int(r["tax_amount"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "cgst_amount": _to_minor_int(r["cgst_amount"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "sgst_amount": _to_minor_int(r["sgst_amount"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "igst_amount": _to_minor_int(r["igst_amount"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "total_amount": _to_minor_int(r["total_amount"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "gross_profit": _to_minor_int(r["gross_profit"], scale=2, min_val=-MAX_MONEY_ABS, max_val=MAX_MONEY_ABS),
                "cash_received": _to_minor_int(r["cash_received"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "change_returned": _to_minor_int(r["change_returned"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
            }
            bind.execute(
                sa.text(
                    """
                    INSERT INTO sales__new (
                        id, invoice_number, idempotency_key, cashier_id, customer_name, customer_phone,
                        payment_method, bill_type, discount_mode, extra_discount_input, subtotal,
                        discount_total, taxable_amount, tax_amount, cgst_amount, sgst_amount, igst_amount,
                        tax_supply_type, tax_pricing_mode_snapshot, total_amount, gross_profit,
                        cash_received, change_returned, store_name_snapshot, store_owner_snapshot,
                        store_address_snapshot, store_city_snapshot, store_phone_snapshot, store_email_snapshot,
                        store_gstin_snapshot, store_gst_registered_snapshot, invoice_footer_snapshot,
                        return_policy_snapshot, store_logo_snapshot, currency_symbol_snapshot, is_demo, created_at
                    ) VALUES (
                        :id, :invoice_number, :idempotency_key, :cashier_id, :customer_name, :customer_phone,
                        :payment_method, :bill_type, :discount_mode, :extra_discount_input, :subtotal,
                        :discount_total, :taxable_amount, :tax_amount, :cgst_amount, :sgst_amount, :igst_amount,
                        :tax_supply_type, :tax_pricing_mode_snapshot, :total_amount, :gross_profit,
                        :cash_received, :change_returned, :store_name_snapshot, :store_owner_snapshot,
                        :store_address_snapshot, :store_city_snapshot, :store_phone_snapshot, :store_email_snapshot,
                        :store_gstin_snapshot, :store_gst_registered_snapshot, :invoice_footer_snapshot,
                        :return_policy_snapshot, :store_logo_snapshot, :currency_symbol_snapshot, :is_demo, :created_at
                    )
                    """
                ),
                params,
            )
        op.execute(sa.text("DROP TABLE sales"))
        op.execute(sa.text("ALTER TABLE sales__new RENAME TO sales"))
        op.execute(sa.text("CREATE INDEX ix_sales_cashier_id ON sales (cashier_id)"))
        op.execute(sa.text("CREATE INDEX ix_sales_created_at ON sales (created_at)"))
        op.execute(sa.text("CREATE UNIQUE INDEX ix_sales_idempotency_key ON sales (idempotency_key)"))
        op.execute(sa.text("CREATE UNIQUE INDEX ix_sales_invoice_number ON sales (invoice_number)"))

        # 5. Sale Items
        op.execute(
            sa.text(
                """
                CREATE TABLE sale_items__new (
                    id CHAR(32) NOT NULL PRIMARY KEY,
                    sale_id CHAR(32) NOT NULL REFERENCES sales(id) ON DELETE CASCADE,
                    product_id CHAR(32) NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
                    product_name_snapshot VARCHAR(200) NOT NULL,
                    sku_snapshot VARCHAR(64) NOT NULL,
                    barcode_snapshot VARCHAR(64),
                    category_name_snapshot VARCHAR(100) NOT NULL,
                    hsn_code_snapshot VARCHAR(16),
                    quantity INTEGER NOT NULL,
                    unit_purchase_cost INTEGER NOT NULL,
                    unit_selling_price INTEGER NOT NULL,
                    discount_amount INTEGER NOT NULL,
                    extra_discount_allocated INTEGER NOT NULL DEFAULT 0,
                    tax_rate_snapshot INTEGER,
                    tax_mode_snapshot VARCHAR(16),
                    taxable_value INTEGER,
                    tax_amount INTEGER NOT NULL DEFAULT 0,
                    cgst_amount INTEGER NOT NULL DEFAULT 0,
                    sgst_amount INTEGER NOT NULL DEFAULT 0,
                    igst_amount INTEGER NOT NULL DEFAULT 0,
                    line_total INTEGER NOT NULL,
                    CONSTRAINT ck_sale_items_quantity_positive CHECK (quantity > 0),
                    CONSTRAINT ck_sale_items_cost_positive CHECK (unit_purchase_cost > 0 AND typeof(unit_purchase_cost) = 'integer'),
                    CONSTRAINT ck_sale_items_price_positive CHECK (unit_selling_price > 0 AND typeof(unit_selling_price) = 'integer'),
                    CONSTRAINT ck_sale_items_discount_non_negative CHECK (discount_amount >= 0 AND typeof(discount_amount) = 'integer'),
                    CONSTRAINT ck_sale_items_line_total_non_negative CHECK (line_total >= 0 AND typeof(line_total) = 'integer'),
                    CONSTRAINT ck_sale_items_extra_disc_non_negative CHECK (extra_discount_allocated >= 0 AND typeof(extra_discount_allocated) = 'integer'),
                    CONSTRAINT ck_sale_items_tax_non_negative CHECK (tax_amount >= 0 AND typeof(tax_amount) = 'integer'),
                    CONSTRAINT ck_sale_items_cgst_non_negative CHECK (cgst_amount >= 0 AND typeof(cgst_amount) = 'integer'),
                    CONSTRAINT ck_sale_items_sgst_non_negative CHECK (sgst_amount >= 0 AND typeof(sgst_amount) = 'integer'),
                    CONSTRAINT ck_sale_items_igst_non_negative CHECK (igst_amount >= 0 AND typeof(igst_amount) = 'integer')
                )
                """
            )
        )
        for row in bind.execute(sa.text("SELECT * FROM sale_items")).mappings().all():
            r = dict(row)
            params = {
                **r,
                "unit_purchase_cost": _to_minor_int(r["unit_purchase_cost"], scale=2, min_val=Decimal("0.01"), max_val=MAX_MONEY_ABS),
                "unit_selling_price": _to_minor_int(r["unit_selling_price"], scale=2, min_val=Decimal("0.01"), max_val=MAX_MONEY_ABS),
                "discount_amount": _to_minor_int(r["discount_amount"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "extra_discount_allocated": _to_minor_int(r["extra_discount_allocated"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "tax_rate_snapshot": _to_minor_int(r["tax_rate_snapshot"], scale=2, min_val=MIN_TAX_RATE, max_val=MAX_TAX_RATE),
                "taxable_value": _to_minor_int(r["taxable_value"], scale=2, min_val=-MAX_MONEY_ABS, max_val=MAX_MONEY_ABS),
                "tax_amount": _to_minor_int(r["tax_amount"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "cgst_amount": _to_minor_int(r["cgst_amount"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "sgst_amount": _to_minor_int(r["sgst_amount"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "igst_amount": _to_minor_int(r["igst_amount"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "line_total": _to_minor_int(r["line_total"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
            }
            bind.execute(
                sa.text(
                    """
                    INSERT INTO sale_items__new (
                        id, sale_id, product_id, product_name_snapshot, sku_snapshot, barcode_snapshot,
                        category_name_snapshot, hsn_code_snapshot, quantity, unit_purchase_cost, unit_selling_price,
                        discount_amount, extra_discount_allocated, tax_rate_snapshot, tax_mode_snapshot,
                        taxable_value, tax_amount, cgst_amount, sgst_amount, igst_amount, line_total
                    ) VALUES (
                        :id, :sale_id, :product_id, :product_name_snapshot, :sku_snapshot, :barcode_snapshot,
                        :category_name_snapshot, :hsn_code_snapshot, :quantity, :unit_purchase_cost, :unit_selling_price,
                        :discount_amount, :extra_discount_allocated, :tax_rate_snapshot, :tax_mode_snapshot,
                        :taxable_value, :tax_amount, :cgst_amount, :sgst_amount, :igst_amount, :line_total
                    )
                    """
                ),
                params,
            )
        op.execute(sa.text("DROP TABLE sale_items"))
        op.execute(sa.text("ALTER TABLE sale_items__new RENAME TO sale_items"))
        op.execute(sa.text("CREATE INDEX ix_sale_items_product_id ON sale_items (product_id)"))
        op.execute(sa.text("CREATE INDEX ix_sale_items_sale_id ON sale_items (sale_id)"))

        # 6. Purchases (add missing partial unique index on SQLite!)
        op.execute(
            sa.text(
                """
                CREATE TABLE purchases__new (
                    id CHAR(32) NOT NULL PRIMARY KEY,
                    purchase_ref VARCHAR(40) NOT NULL UNIQUE,
                    supplier_id CHAR(32) NOT NULL REFERENCES suppliers(id) ON DELETE RESTRICT,
                    supplier_invoice_number VARCHAR(80) NOT NULL DEFAULT '',
                    purchase_date DATE NOT NULL,
                    status VARCHAR(16) NOT NULL DEFAULT 'DRAFT',
                    subtotal INTEGER NOT NULL,
                    tax_amount INTEGER NOT NULL DEFAULT 0,
                    total_amount INTEGER NOT NULL,
                    notes VARCHAR(500) NOT NULL DEFAULT '',
                    created_by_id CHAR(32) NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                    confirmed_by_id CHAR(32) REFERENCES users(id) ON DELETE SET NULL,
                    confirmed_at DATETIME,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL,
                    CONSTRAINT ck_purchases_status CHECK (status IN ('DRAFT', 'CONFIRMED')),
                    CONSTRAINT ck_purchases_subtotal_non_negative CHECK (subtotal >= 0 AND typeof(subtotal) = 'integer'),
                    CONSTRAINT ck_purchases_tax_non_negative CHECK (tax_amount >= 0 AND typeof(tax_amount) = 'integer'),
                    CONSTRAINT ck_purchases_total_non_negative CHECK (total_amount >= 0 AND typeof(total_amount) = 'integer')
                )
                """
            )
        )
        for row in bind.execute(sa.text("SELECT * FROM purchases")).mappings().all():
            r = dict(row)
            params = {
                **r,
                "subtotal": _to_minor_int(r["subtotal"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "tax_amount": _to_minor_int(r["tax_amount"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "total_amount": _to_minor_int(r["total_amount"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
            }
            bind.execute(
                sa.text(
                    """
                    INSERT INTO purchases__new (
                        id, purchase_ref, supplier_id, supplier_invoice_number, purchase_date, status,
                        subtotal, tax_amount, total_amount, notes, created_by_id, confirmed_by_id,
                        confirmed_at, created_at, updated_at
                    ) VALUES (
                        :id, :purchase_ref, :supplier_id, :supplier_invoice_number, :purchase_date, :status,
                        :subtotal, :tax_amount, :total_amount, :notes, :created_by_id, :confirmed_by_id,
                        :confirmed_at, :created_at, :updated_at
                    )
                    """
                ),
                params,
            )
        op.execute(sa.text("DROP TABLE purchases"))
        op.execute(sa.text("ALTER TABLE purchases__new RENAME TO purchases"))
        op.execute(sa.text("CREATE INDEX ix_purchases_purchase_ref ON purchases (purchase_ref)"))
        op.execute(sa.text("CREATE INDEX ix_purchases_supplier_id ON purchases (supplier_id)"))
        op.execute(sa.text("CREATE INDEX ix_purchases_status ON purchases (status)"))
        op.execute(sa.text("CREATE INDEX ix_purchases_created_at ON purchases (created_at)"))
        op.execute(
            sa.text(
                "CREATE UNIQUE INDEX uq_purchases_supplier_invoice_nonempty "
                "ON purchases (supplier_id, lower(supplier_invoice_number)) "
                "WHERE supplier_invoice_number <> ''"
            )
        )

        # 7. Purchase Items
        op.execute(
            sa.text(
                """
                CREATE TABLE purchase_items__new (
                    id CHAR(32) NOT NULL PRIMARY KEY,
                    purchase_id CHAR(32) NOT NULL REFERENCES purchases(id) ON DELETE CASCADE,
                    product_id CHAR(32) NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
                    quantity_received INTEGER NOT NULL,
                    unit_purchase_cost INTEGER NOT NULL,
                    tax_rate INTEGER NOT NULL DEFAULT 0,
                    tax_amount INTEGER NOT NULL DEFAULT 0,
                    line_total INTEGER NOT NULL,
                    CONSTRAINT ck_purchase_items_qty_positive CHECK (quantity_received > 0),
                    CONSTRAINT ck_purchase_items_cost_positive CHECK (unit_purchase_cost > 0 AND typeof(unit_purchase_cost) = 'integer'),
                    CONSTRAINT ck_purchase_items_tax_rate_range CHECK (tax_rate >= 0 AND tax_rate <= 2800 AND typeof(tax_rate) = 'integer'),
                    CONSTRAINT ck_purchase_items_tax_non_negative CHECK (tax_amount >= 0 AND typeof(tax_amount) = 'integer'),
                    CONSTRAINT ck_purchase_items_total_non_negative CHECK (line_total >= 0 AND typeof(line_total) = 'integer')
                )
                """
            )
        )
        for row in bind.execute(sa.text("SELECT * FROM purchase_items")).mappings().all():
            r = dict(row)
            params = {
                **r,
                "unit_purchase_cost": _to_minor_int(r["unit_purchase_cost"], scale=2, min_val=Decimal("0.01"), max_val=MAX_MONEY_ABS),
                "tax_rate": _to_minor_int(r["tax_rate"], scale=2, min_val=MIN_TAX_RATE, max_val=MAX_TAX_RATE),
                "tax_amount": _to_minor_int(r["tax_amount"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "line_total": _to_minor_int(r["line_total"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
            }
            bind.execute(
                sa.text(
                    """
                    INSERT INTO purchase_items__new (
                        id, purchase_id, product_id, quantity_received, unit_purchase_cost,
                        tax_rate, tax_amount, line_total
                    ) VALUES (
                        :id, :purchase_id, :product_id, :quantity_received, :unit_purchase_cost,
                        :tax_rate, :tax_amount, :line_total
                    )
                    """
                ),
                params,
            )
        op.execute(sa.text("DROP TABLE purchase_items"))
        op.execute(sa.text("ALTER TABLE purchase_items__new RENAME TO purchase_items"))
        op.execute(sa.text("CREATE INDEX ix_purchase_items_purchase_id ON purchase_items (purchase_id)"))
        op.execute(sa.text("CREATE INDEX ix_purchase_items_product_id ON purchase_items (product_id)"))

        # 8. Sales Returns
        op.execute(
            sa.text(
                """
                CREATE TABLE sales_returns__new (
                    id CHAR(32) NOT NULL PRIMARY KEY,
                    return_number VARCHAR(40) NOT NULL UNIQUE,
                    sale_id CHAR(32) NOT NULL REFERENCES sales(id) ON DELETE RESTRICT,
                    processed_by_id CHAR(32) NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                    idempotency_key VARCHAR(128) UNIQUE,
                    refund_method VARCHAR(20) NOT NULL,
                    reason VARCHAR(255) NOT NULL,
                    subtotal_refund INTEGER NOT NULL,
                    tax_refund INTEGER NOT NULL DEFAULT 0,
                    total_refund INTEGER NOT NULL,
                    profit_reversal INTEGER NOT NULL,
                    created_at DATETIME NOT NULL,
                    CONSTRAINT ck_sales_returns_refund_method CHECK (refund_method IN ('Cash', 'UPI', 'Card')),
                    CONSTRAINT ck_sales_returns_subtotal_non_negative CHECK (subtotal_refund >= 0 AND typeof(subtotal_refund) = 'integer'),
                    CONSTRAINT ck_sales_returns_tax_non_negative CHECK (tax_refund >= 0 AND typeof(tax_refund) = 'integer'),
                    CONSTRAINT ck_sales_returns_total_non_negative CHECK (total_refund >= 0 AND typeof(total_refund) = 'integer'),
                    CONSTRAINT ck_sales_returns_profit_int CHECK (typeof(profit_reversal) = 'integer')
                )
                """
            )
        )
        for row in bind.execute(sa.text("SELECT * FROM sales_returns")).mappings().all():
            r = dict(row)
            params = {
                **r,
                "subtotal_refund": _to_minor_int(r["subtotal_refund"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "tax_refund": _to_minor_int(r["tax_refund"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "total_refund": _to_minor_int(r["total_refund"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "profit_reversal": _to_minor_int(r["profit_reversal"], scale=2, min_val=-MAX_MONEY_ABS, max_val=MAX_MONEY_ABS),
            }
            bind.execute(
                sa.text(
                    """
                    INSERT INTO sales_returns__new (
                        id, return_number, sale_id, processed_by_id, idempotency_key, refund_method,
                        reason, subtotal_refund, tax_refund, total_refund, profit_reversal, created_at
                    ) VALUES (
                        :id, :return_number, :sale_id, :processed_by_id, :idempotency_key, :refund_method,
                        :reason, :subtotal_refund, :tax_refund, :total_refund, :profit_reversal, :created_at
                    )
                    """
                ),
                params,
            )
        op.execute(sa.text("DROP TABLE sales_returns"))
        op.execute(sa.text("ALTER TABLE sales_returns__new RENAME TO sales_returns"))
        op.execute(sa.text("CREATE INDEX ix_sales_returns_return_number ON sales_returns (return_number)"))
        op.execute(sa.text("CREATE INDEX ix_sales_returns_sale_id ON sales_returns (sale_id)"))
        op.execute(sa.text("CREATE INDEX ix_sales_returns_created_at ON sales_returns (created_at)"))

        # 9. Return Items
        op.execute(
            sa.text(
                """
                CREATE TABLE return_items__new (
                    id CHAR(32) NOT NULL PRIMARY KEY,
                    return_id CHAR(32) NOT NULL REFERENCES sales_returns(id) ON DELETE CASCADE,
                    sale_item_id CHAR(32) NOT NULL REFERENCES sale_items(id) ON DELETE RESTRICT,
                    product_id CHAR(32) NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
                    quantity INTEGER NOT NULL,
                    condition VARCHAR(16) NOT NULL,
                    net_refund_amount INTEGER NOT NULL,
                    tax_refund_amount INTEGER NOT NULL,
                    line_refund_total INTEGER NOT NULL,
                    cost_reversal_total INTEGER NOT NULL,
                    CONSTRAINT ck_return_items_qty_positive CHECK (quantity > 0),
                    CONSTRAINT ck_return_items_condition CHECK (condition IN ('RESELLABLE', 'DAMAGED')),
                    CONSTRAINT ck_return_items_net_non_negative CHECK (net_refund_amount >= 0 AND typeof(net_refund_amount) = 'integer'),
                    CONSTRAINT ck_return_items_tax_non_negative CHECK (tax_refund_amount >= 0 AND typeof(tax_refund_amount) = 'integer'),
                    CONSTRAINT ck_return_items_total_non_negative CHECK (line_refund_total >= 0 AND typeof(line_refund_total) = 'integer'),
                    CONSTRAINT ck_return_items_cost_non_negative CHECK (cost_reversal_total >= 0 AND typeof(cost_reversal_total) = 'integer')
                )
                """
            )
        )
        for row in bind.execute(sa.text("SELECT * FROM return_items")).mappings().all():
            r = dict(row)
            params = {
                **r,
                "net_refund_amount": _to_minor_int(r["net_refund_amount"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "tax_refund_amount": _to_minor_int(r["tax_refund_amount"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "line_refund_total": _to_minor_int(r["line_refund_total"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
                "cost_reversal_total": _to_minor_int(r["cost_reversal_total"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS),
            }
            bind.execute(
                sa.text(
                    """
                    INSERT INTO return_items__new (
                        id, return_id, sale_item_id, product_id, quantity, condition,
                        net_refund_amount, tax_refund_amount, line_refund_total, cost_reversal_total
                    ) VALUES (
                        :id, :return_id, :sale_item_id, :product_id, :quantity, :condition,
                        :net_refund_amount, :tax_refund_amount, :line_refund_total, :cost_reversal_total
                    )
                    """
                ),
                params,
            )
        op.execute(sa.text("DROP TABLE return_items"))
        op.execute(sa.text("ALTER TABLE return_items__new RENAME TO return_items"))
        op.execute(sa.text("CREATE INDEX ix_return_items_return_id ON return_items (return_id)"))
        op.execute(sa.text("CREATE INDEX ix_return_items_sale_item_id ON return_items (sale_item_id)"))
        op.execute(sa.text("CREATE INDEX ix_return_items_product_id ON return_items (product_id)"))

        # 10. Stock Movements (restore FKs to purchases & sales_returns and updated CHECKs skipped in 0004!)
        op.execute(
            sa.text(
                """
                CREATE TABLE stock_movements__new (
                    id CHAR(32) NOT NULL PRIMARY KEY,
                    product_id CHAR(32) NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
                    actor_id CHAR(32) NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                    sale_id CHAR(32) REFERENCES sales(id) ON DELETE SET NULL,
                    purchase_id CHAR(32) REFERENCES purchases(id) ON DELETE SET NULL,
                    return_id CHAR(32) REFERENCES sales_returns(id) ON DELETE SET NULL,
                    movement_type VARCHAR(32) NOT NULL,
                    previous_quantity INTEGER NOT NULL,
                    quantity_change INTEGER NOT NULL,
                    new_quantity INTEGER NOT NULL,
                    unit_cost_snapshot INTEGER,
                    reason VARCHAR(255) NOT NULL,
                    is_demo BOOLEAN NOT NULL,
                    created_at DATETIME NOT NULL,
                    CONSTRAINT ck_stock_movements_type CHECK (
                        movement_type IN (
                            'RESTOCK', 'ADJUSTMENT', 'SALE', 'INITIAL_SEED',
                            'PURCHASE', 'RETURN_RESTOCK', 'RETURN_DAMAGED'
                        )
                    ),
                    CONSTRAINT ck_stock_movements_prev_non_negative CHECK (previous_quantity >= 0),
                    CONSTRAINT ck_stock_movements_change_non_zero CHECK (
                        quantity_change != 0 OR movement_type = 'RETURN_DAMAGED'
                    ),
                    CONSTRAINT ck_stock_movements_new_non_negative CHECK (new_quantity >= 0),
                    CONSTRAINT ck_stock_movements_unit_cost_int CHECK (
                        unit_cost_snapshot IS NULL OR (unit_cost_snapshot >= 0 AND typeof(unit_cost_snapshot) = 'integer')
                    )
                )
                """
            )
        )
        for row in bind.execute(sa.text("SELECT * FROM stock_movements")).mappings().all():
            r = dict(row)
            params = {
                **r,
                "unit_cost_snapshot": _to_minor_int(
                    r["unit_cost_snapshot"], scale=2, min_val=Decimal("0"), max_val=MAX_MONEY_ABS
                ),
            }
            bind.execute(
                sa.text(
                    """
                    INSERT INTO stock_movements__new (
                        id, product_id, actor_id, sale_id, purchase_id, return_id,
                        movement_type, previous_quantity, quantity_change, new_quantity,
                        unit_cost_snapshot, reason, is_demo, created_at
                    ) VALUES (
                        :id, :product_id, :actor_id, :sale_id, :purchase_id, :return_id,
                        :movement_type, :previous_quantity, :quantity_change, :new_quantity,
                        :unit_cost_snapshot, :reason, :is_demo, :created_at
                    )
                    """
                ),
                params,
            )
        op.execute(sa.text("DROP TABLE stock_movements"))
        op.execute(sa.text("ALTER TABLE stock_movements__new RENAME TO stock_movements"))
        op.execute(sa.text("CREATE INDEX ix_stock_movements_actor_id ON stock_movements (actor_id)"))
        op.execute(sa.text("CREATE INDEX ix_stock_movements_created_at ON stock_movements (created_at)"))
        op.execute(sa.text("CREATE INDEX ix_stock_movements_product_id ON stock_movements (product_id)"))
    finally:
        bind.execute(sa.text("PRAGMA foreign_keys = ON"))

    integrity = [r[0] for r in bind.execute(sa.text("PRAGMA integrity_check")).fetchall() if str(r[0]).lower() != "ok"]
    fks = bind.execute(sa.text("PRAGMA foreign_key_check")).fetchall()
    if integrity or fks:
        raise RuntimeError(f"SQLite post-migration validation failed: integrity={integrity} fks={fks}")


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        _upgrade_sqlite(bind)
    else:
        _upgrade_postgresql(bind)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        raise RuntimeError("Downgrade from SQLite minor-unit schema 0005 is disabled; restore from pre-migration backup instead.")

    op.drop_constraint("ck_products_purchase_exact_positive", "products", type_="check")
    op.drop_column("products", "purchase_price_exact")

    op.drop_constraint("ck_store_settings_backup_retention_range", "store_settings", type_="check")
    op.drop_constraint("ck_store_settings_setup_mode", "store_settings", type_="check")
    op.drop_constraint("ck_store_settings_barcode_size", "store_settings", type_="check")
    for col in (
        "last_backup_at",
        "custom_backup_dir",
        "backup_retention_count",
        "auto_backup_enabled",
        "default_barcode_size",
        "state_name",
        "db_instance_id",
        "setup_mode",
        "setup_completed",
    ):
        op.drop_column("store_settings", col)

    op.drop_constraint("ck_users_token_version_positive", "users", type_="check")
    op.drop_column("users", "recovery_code_generated_at")
    op.drop_column("users", "recovery_code_hash")
    op.drop_column("users", "token_version")
