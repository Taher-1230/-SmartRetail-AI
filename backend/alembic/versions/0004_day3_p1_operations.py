"""Day 3 P1 operational modules: suppliers, purchases, sales returns, and stock movement links.

Revision ID: 0004_day3_p1_operations
Revises: 0003_day3_p0_core_billing
Create Date: 2026-12-02 18:45:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_day3_p1_operations"
down_revision: Union[str, Sequence[str], None] = "0003_day3_p0_core_billing"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_P1_TABLES = ("suppliers", "purchases", "purchase_items", "sales_returns", "return_items")
SUPABASE_API_ROLES = ("anon", "authenticated")


def _lock_p1_tables_for_rls() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    for table in NEW_P1_TABLES:
        op.execute(sa.text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
    for role in SUPABASE_API_ROLES:
        role_exists = bind.execute(
            sa.text("SELECT 1 FROM pg_roles WHERE rolname = :role"),
            {"role": role},
        ).scalar()
        if role_exists:
            for table in NEW_P1_TABLES:
                op.execute(sa.text(f'REVOKE ALL ON TABLE "{table}" FROM "{role}"'))


def upgrade() -> None:
    op.create_table(
        "suppliers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("contact_person", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("phone", sa.String(length=40), nullable=False, server_default=""),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("address", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("gstin", sa.String(length=20), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_suppliers_name"),
    )
    op.create_index("ix_suppliers_name", "suppliers", ["name"])
    op.create_index("ix_suppliers_is_active", "suppliers", ["is_active"])

    op.create_table(
        "purchases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("purchase_ref", sa.String(length=40), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_invoice_number", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("purchase_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="DRAFT"),
        sa.Column("subtotal", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("tax_amount", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("total_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column("confirmed_by_id", sa.Uuid(), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["confirmed_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("purchase_ref", name="uq_purchases_ref"),
        sa.CheckConstraint("status IN ('DRAFT', 'CONFIRMED')", name="ck_purchases_status"),
        sa.CheckConstraint("subtotal >= 0", name="ck_purchases_subtotal_non_negative"),
        sa.CheckConstraint("tax_amount >= 0", name="ck_purchases_tax_non_negative"),
        sa.CheckConstraint("total_amount >= 0", name="ck_purchases_total_non_negative"),
    )
    op.create_index("ix_purchases_purchase_ref", "purchases", ["purchase_ref"])
    op.create_index("ix_purchases_supplier_id", "purchases", ["supplier_id"])
    op.create_index("ix_purchases_status", "purchases", ["status"])
    op.create_index("ix_purchases_created_at", "purchases", ["created_at"])

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            sa.text(
                "CREATE UNIQUE INDEX uq_purchases_supplier_invoice_nonempty "
                "ON purchases (supplier_id, lower(supplier_invoice_number)) "
                "WHERE supplier_invoice_number <> ''"
            )
        )

    op.create_table(
        "purchase_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("purchase_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("quantity_received", sa.Integer(), nullable=False),
        sa.Column("unit_purchase_cost", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("tax_rate", sa.Numeric(precision=5, scale=2), nullable=False, server_default="0.00"),
        sa.Column("tax_amount", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("line_total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.ForeignKeyConstraint(["purchase_id"], ["purchases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("quantity_received > 0", name="ck_purchase_items_qty_positive"),
        sa.CheckConstraint("unit_purchase_cost > 0", name="ck_purchase_items_cost_positive"),
        sa.CheckConstraint("tax_rate >= 0 AND tax_rate <= 28", name="ck_purchase_items_tax_rate_range"),
        sa.CheckConstraint("tax_amount >= 0", name="ck_purchase_items_tax_non_negative"),
        sa.CheckConstraint("line_total >= 0", name="ck_purchase_items_total_non_negative"),
    )
    op.create_index("ix_purchase_items_purchase_id", "purchase_items", ["purchase_id"])
    op.create_index("ix_purchase_items_product_id", "purchase_items", ["product_id"])

    op.create_table(
        "sales_returns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("return_number", sa.String(length=40), nullable=False),
        sa.Column("sale_id", sa.Uuid(), nullable=False),
        sa.Column("processed_by_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("refund_method", sa.String(length=20), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=False),
        sa.Column("subtotal_refund", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("tax_refund", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("total_refund", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("profit_reversal", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["sale_id"], ["sales.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["processed_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("return_number", name="uq_sales_returns_number"),
        sa.UniqueConstraint("idempotency_key", name="uq_sales_returns_idempotency"),
        sa.CheckConstraint("refund_method IN ('Cash', 'UPI', 'Card')", name="ck_sales_returns_refund_method"),
        sa.CheckConstraint("subtotal_refund >= 0", name="ck_sales_returns_subtotal_non_negative"),
        sa.CheckConstraint("tax_refund >= 0", name="ck_sales_returns_tax_non_negative"),
        sa.CheckConstraint("total_refund >= 0", name="ck_sales_returns_total_non_negative"),
    )
    op.create_index("ix_sales_returns_return_number", "sales_returns", ["return_number"])
    op.create_index("ix_sales_returns_sale_id", "sales_returns", ["sale_id"])
    op.create_index("ix_sales_returns_created_at", "sales_returns", ["created_at"])

    op.create_table(
        "return_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("return_id", sa.Uuid(), nullable=False),
        sa.Column("sale_item_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("condition", sa.String(length=16), nullable=False),
        sa.Column("net_refund_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("tax_refund_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("line_refund_total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("cost_reversal_total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.ForeignKeyConstraint(["return_id"], ["sales_returns.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sale_item_id"], ["sale_items.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("quantity > 0", name="ck_return_items_qty_positive"),
        sa.CheckConstraint("condition IN ('RESELLABLE', 'DAMAGED')", name="ck_return_items_condition"),
        sa.CheckConstraint("net_refund_amount >= 0", name="ck_return_items_net_non_negative"),
        sa.CheckConstraint("tax_refund_amount >= 0", name="ck_return_items_tax_non_negative"),
        sa.CheckConstraint("line_refund_total >= 0", name="ck_return_items_total_non_negative"),
        sa.CheckConstraint("cost_reversal_total >= 0", name="ck_return_items_cost_non_negative"),
    )
    op.create_index("ix_return_items_return_id", "return_items", ["return_id"])
    op.create_index("ix_return_items_sale_item_id", "return_items", ["sale_item_id"])
    op.create_index("ix_return_items_product_id", "return_items", ["product_id"])

    op.add_column("stock_movements", sa.Column("purchase_id", sa.Uuid(), nullable=True))
    op.add_column("stock_movements", sa.Column("return_id", sa.Uuid(), nullable=True))
    op.add_column(
        "stock_movements",
        sa.Column("unit_cost_snapshot", sa.Numeric(precision=12, scale=2), nullable=True),
    )

    if bind.dialect.name == "postgresql":
        op.create_foreign_key(
            "fk_stock_movements_purchase",
            "stock_movements",
            "purchases",
            ["purchase_id"],
            ["id"],
            ondelete="SET NULL",
        )
        op.create_foreign_key(
            "fk_stock_movements_return",
            "stock_movements",
            "sales_returns",
            ["return_id"],
            ["id"],
            ondelete="SET NULL",
        )
        op.drop_constraint("ck_stock_movements_type", "stock_movements", type_="check")
        op.create_check_constraint(
            "ck_stock_movements_type",
            "stock_movements",
            "movement_type IN ('RESTOCK', 'ADJUSTMENT', 'SALE', 'INITIAL_SEED', 'PURCHASE', 'RETURN_RESTOCK', 'RETURN_DAMAGED')",
        )
        op.drop_constraint("ck_stock_movements_change_non_zero", "stock_movements", type_="check")
        op.create_check_constraint(
            "ck_stock_movements_change_non_zero",
            "stock_movements",
            "(quantity_change != 0 OR movement_type = 'RETURN_DAMAGED')",
        )

    _lock_p1_tables_for_rls()


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.drop_constraint("ck_stock_movements_change_non_zero", "stock_movements", type_="check")
        op.create_check_constraint(
            "ck_stock_movements_change_non_zero", "stock_movements", "quantity_change != 0"
        )
        op.drop_constraint("ck_stock_movements_type", "stock_movements", type_="check")
        op.create_check_constraint(
            "ck_stock_movements_type",
            "stock_movements",
            "movement_type IN ('RESTOCK', 'ADJUSTMENT', 'SALE', 'INITIAL_SEED')",
        )
        op.drop_constraint("fk_stock_movements_return", "stock_movements", type_="foreignkey")
        op.drop_constraint("fk_stock_movements_purchase", "stock_movements", type_="foreignkey")

    op.drop_column("stock_movements", "unit_cost_snapshot")
    op.drop_column("stock_movements", "return_id")
    op.drop_column("stock_movements", "purchase_id")

    op.drop_table("return_items")
    op.drop_table("sales_returns")
    op.drop_table("purchase_items")
    op.drop_table("purchases")
    op.drop_table("suppliers")
