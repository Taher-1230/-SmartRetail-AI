"""Day 3 P0 core billing schema: store settings, atomic counters, tax/barcode fields, and snapshots.

Revision ID: 0003_day3_p0_core_billing
Revises: 0002_enable_rls_lockdown
Create Date: 2026-12-02 18:15:00

Safety guarantees:
- Uses unqualified table names so migrations run identically inside isolated test schemas.
- Enables PostgreSQL RLS and revokes anon/authenticated grants on new tables in the same migration.
- Preserves all existing Day 1-2 rows untouched; leaves historical store snapshots NULL and tags demo sales LEGACY_DEMO.
- Seeds one default StoreSetting row for "Janta Creation" with blank unverified details and GST disabled.
"""
import uuid
from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_day3_p0_core_billing"
down_revision: Union[str, Sequence[str], None] = "0002_enable_rls_lockdown"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_P0_TABLES = ("store_settings", "document_counters")
SUPABASE_API_ROLES = ("anon", "authenticated")


def _lock_new_tables_for_rls() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    for table in NEW_P0_TABLES:
        op.execute(sa.text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
    for role in SUPABASE_API_ROLES:
        role_exists = bind.execute(
            sa.text("SELECT 1 FROM pg_roles WHERE rolname = :role"),
            {"role": role},
        ).scalar()
        if role_exists:
            for table in NEW_P0_TABLES:
                op.execute(sa.text(f'REVOKE ALL ON TABLE "{table}" FROM "{role}"'))


def upgrade() -> None:
    op.create_table(
        "store_settings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("singleton_key", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("store_name", sa.String(length=150), nullable=False, server_default="Janta Creation"),
        sa.Column("owner_name", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("logo_data_url", sa.Text(), nullable=True),
        sa.Column("address", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("city_state_pin", sa.String(length=150), nullable=False, server_default=""),
        sa.Column("phone", sa.String(length=40), nullable=False, server_default=""),
        sa.Column("email", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("is_gst_registered", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("gstin", sa.String(length=20), nullable=True),
        sa.Column("store_state_code", sa.String(length=4), nullable=False, server_default=""),
        sa.Column("invoice_prefix", sa.String(length=16), nullable=False, server_default="JC"),
        sa.Column("currency_code", sa.String(length=8), nullable=False, server_default="INR"),
        sa.Column("currency_symbol", sa.String(length=8), nullable=False, server_default="₹"),
        sa.Column("tax_pricing_mode", sa.String(length=16), nullable=False, server_default="EXCLUSIVE"),
        sa.Column("default_tax_rate", sa.Numeric(precision=5, scale=2), nullable=False, server_default="0.00"),
        sa.Column("default_printer_format", sa.String(length=16), nullable=False, server_default="80MM"),
        sa.Column("default_reorder_threshold", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("invoice_footer", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("return_policy", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("updated_by_id", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("singleton_key", name="uq_store_settings_singleton"),
        sa.CheckConstraint("singleton_key = 1", name="ck_store_settings_singleton"),
        sa.CheckConstraint(
            "tax_pricing_mode IN ('EXCLUSIVE', 'INCLUSIVE')",
            name="ck_store_settings_tax_pricing_mode",
        ),
        sa.CheckConstraint(
            "default_tax_rate >= 0 AND default_tax_rate <= 28",
            name="ck_store_settings_tax_rate_range",
        ),
        sa.CheckConstraint(
            "default_printer_format IN ('A4', '80MM', '58MM')",
            name="ck_store_settings_printer_format",
        ),
        sa.CheckConstraint(
            "default_reorder_threshold >= 0",
            name="ck_store_settings_threshold_non_negative",
        ),
    )

    op.create_table(
        "document_counters",
        sa.Column("counter_key", sa.String(length=64), nullable=False),
        sa.Column("last_value", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("counter_key"),
        sa.CheckConstraint("last_value >= 0", name="ck_document_counters_non_negative"),
    )

    # Products extensions (preserve existing barcodes as MANUFACTURER)
    op.add_column(
        "products",
        sa.Column("barcode_source", sa.String(length=16), nullable=False, server_default="MANUFACTURER"),
    )
    op.add_column("products", sa.Column("hsn_code", sa.String(length=16), nullable=True))
    op.add_column(
        "products",
        sa.Column("tax_rate", sa.Numeric(precision=5, scale=2), nullable=False, server_default="0.00"),
    )
    op.add_column("products", sa.Column("tax_mode_override", sa.String(length=16), nullable=True))
    op.add_column("products", sa.Column("image_url", sa.String(length=500), nullable=True))

    # Sales extensions (preserve existing sales untouched; mark legacy demo sales explicitly)
    op.add_column(
        "sales",
        sa.Column("bill_type", sa.String(length=20), nullable=False, server_default="RETAIL_BILL"),
    )
    op.add_column(
        "sales",
        sa.Column("discount_mode", sa.String(length=16), nullable=False, server_default="AMOUNT"),
    )
    op.add_column(
        "sales",
        sa.Column("extra_discount_input", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
    )
    op.add_column("sales", sa.Column("taxable_amount", sa.Numeric(precision=12, scale=2), nullable=True))
    op.add_column(
        "sales",
        sa.Column("cgst_amount", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
    )
    op.add_column(
        "sales",
        sa.Column("sgst_amount", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
    )
    op.add_column(
        "sales",
        sa.Column("igst_amount", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
    )
    op.add_column(
        "sales",
        sa.Column("tax_supply_type", sa.String(length=16), nullable=False, server_default="INTRA_STATE"),
    )
    op.add_column(
        "sales",
        sa.Column("tax_pricing_mode_snapshot", sa.String(length=16), nullable=False, server_default="EXCLUSIVE"),
    )
    op.add_column("sales", sa.Column("cash_received", sa.Numeric(precision=12, scale=2), nullable=True))
    op.add_column("sales", sa.Column("change_returned", sa.Numeric(precision=12, scale=2), nullable=True))

    op.add_column("sales", sa.Column("store_name_snapshot", sa.String(length=150), nullable=True))
    op.add_column("sales", sa.Column("store_owner_snapshot", sa.String(length=120), nullable=True))
    op.add_column("sales", sa.Column("store_address_snapshot", sa.String(length=300), nullable=True))
    op.add_column("sales", sa.Column("store_city_snapshot", sa.String(length=150), nullable=True))
    op.add_column("sales", sa.Column("store_phone_snapshot", sa.String(length=40), nullable=True))
    op.add_column("sales", sa.Column("store_email_snapshot", sa.String(length=255), nullable=True))
    op.add_column("sales", sa.Column("store_gstin_snapshot", sa.String(length=20), nullable=True))
    op.add_column("sales", sa.Column("store_gst_registered_snapshot", sa.Boolean(), nullable=True))
    op.add_column("sales", sa.Column("invoice_footer_snapshot", sa.String(length=300), nullable=True))
    op.add_column("sales", sa.Column("return_policy_snapshot", sa.String(length=500), nullable=True))
    op.add_column("sales", sa.Column("store_logo_snapshot", sa.Text(), nullable=True))
    op.add_column("sales", sa.Column("currency_symbol_snapshot", sa.String(length=8), nullable=True))

    # Sale items extensions
    op.add_column("sale_items", sa.Column("barcode_snapshot", sa.String(length=64), nullable=True))
    op.add_column("sale_items", sa.Column("hsn_code_snapshot", sa.String(length=16), nullable=True))
    op.add_column(
        "sale_items",
        sa.Column("extra_discount_allocated", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
    )
    op.add_column("sale_items", sa.Column("tax_rate_snapshot", sa.Numeric(precision=5, scale=2), nullable=True))
    op.add_column("sale_items", sa.Column("tax_mode_snapshot", sa.String(length=16), nullable=True))
    op.add_column("sale_items", sa.Column("taxable_value", sa.Numeric(precision=12, scale=2), nullable=True))
    op.add_column(
        "sale_items",
        sa.Column("tax_amount", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
    )
    op.add_column(
        "sale_items",
        sa.Column("cgst_amount", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
    )
    op.add_column(
        "sale_items",
        sa.Column("sgst_amount", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
    )
    op.add_column(
        "sale_items",
        sa.Column("igst_amount", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
    )

    # Identify pre-existing demo sales accurately without inventing store snapshots
    op.execute(sa.text("UPDATE sales SET bill_type = 'LEGACY_DEMO' WHERE is_demo = TRUE"))

    # Add check constraints cleanly via dialect guard
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.create_check_constraint(
            "ck_products_barcode_source", "products", "barcode_source IN ('INTERNAL', 'MANUFACTURER')"
        )
        op.create_check_constraint(
            "ck_products_tax_rate_range", "products", "tax_rate >= 0 AND tax_rate <= 28"
        )
        op.create_check_constraint(
            "ck_products_tax_mode_override",
            "products",
            "tax_mode_override IS NULL OR tax_mode_override IN ('EXCLUSIVE', 'INCLUSIVE')",
        )
        op.create_check_constraint(
            "ck_sales_bill_type", "sales", "bill_type IN ('TAX_INVOICE', 'RETAIL_BILL', 'LEGACY_DEMO')"
        )
        op.create_check_constraint(
            "ck_sales_discount_mode", "sales", "discount_mode IN ('AMOUNT', 'PERCENT')"
        )
        op.create_check_constraint(
            "ck_sales_tax_supply_type", "sales", "tax_supply_type IN ('INTRA_STATE', 'INTER_STATE')"
        )
        op.create_check_constraint("ck_sales_cgst_non_negative", "sales", "cgst_amount >= 0")
        op.create_check_constraint("ck_sales_sgst_non_negative", "sales", "sgst_amount >= 0")
        op.create_check_constraint("ck_sales_igst_non_negative", "sales", "igst_amount >= 0")
        op.create_check_constraint(
            "ck_sales_cash_received_non_negative",
            "sales",
            "cash_received IS NULL OR cash_received >= 0",
        )
        op.create_check_constraint(
            "ck_sales_change_returned_non_negative",
            "sales",
            "change_returned IS NULL OR change_returned >= 0",
        )
        op.create_check_constraint(
            "ck_sale_items_extra_disc_non_negative", "sale_items", "extra_discount_allocated >= 0"
        )
        op.create_check_constraint("ck_sale_items_tax_non_negative", "sale_items", "tax_amount >= 0")
        op.create_check_constraint("ck_sale_items_cgst_non_negative", "sale_items", "cgst_amount >= 0")
        op.create_check_constraint("ck_sale_items_sgst_non_negative", "sale_items", "sgst_amount >= 0")
        op.create_check_constraint("ck_sale_items_igst_non_negative", "sale_items", "igst_amount >= 0")

    # Seed the initial single StoreSetting row for Janta Creation cleanly
    now = datetime.now(timezone.utc)
    bind.execute(
        sa.text(
            """
            INSERT INTO store_settings (
                id, singleton_key, store_name, owner_name, logo_data_url,
                address, city_state_pin, phone, email, is_gst_registered,
                gstin, store_state_code, invoice_prefix, currency_code,
                currency_symbol, tax_pricing_mode, default_tax_rate,
                default_printer_format, default_reorder_threshold,
                invoice_footer, return_policy, updated_by_id, updated_at
            ) VALUES (
                :id, 1, 'Janta Creation', '', NULL,
                '', '', '', '', :gst_reg,
                NULL, '', 'JC', 'INR',
                '₹', 'EXCLUSIVE', 0.00,
                '80MM', 5,
                '', '', NULL, :updated_at
            )
            """
        ),
        {"id": str(uuid.uuid4()), "gst_reg": False, "updated_at": now},
    )

    _lock_new_tables_for_rls()


def downgrade() -> None:
    for col in (
        "igst_amount",
        "sgst_amount",
        "cgst_amount",
        "tax_amount",
        "taxable_value",
        "tax_mode_snapshot",
        "tax_rate_snapshot",
        "extra_discount_allocated",
        "hsn_code_snapshot",
        "barcode_snapshot",
    ):
        op.drop_column("sale_items", col)

    for col in (
        "currency_symbol_snapshot",
        "store_logo_snapshot",
        "return_policy_snapshot",
        "invoice_footer_snapshot",
        "store_gst_registered_snapshot",
        "store_gstin_snapshot",
        "store_email_snapshot",
        "store_phone_snapshot",
        "store_city_snapshot",
        "store_address_snapshot",
        "store_owner_snapshot",
        "store_name_snapshot",
        "change_returned",
        "cash_received",
        "tax_pricing_mode_snapshot",
        "tax_supply_type",
        "igst_amount",
        "sgst_amount",
        "cgst_amount",
        "taxable_amount",
        "extra_discount_input",
        "discount_mode",
        "bill_type",
    ):
        op.drop_column("sales", col)

    for col in ("image_url", "tax_mode_override", "tax_rate", "hsn_code", "barcode_source"):
        op.drop_column("products", col)

    op.drop_table("document_counters")
    op.drop_table("store_settings")
