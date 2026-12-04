"""Add order terms, reserved stock and advance provenance."""

from alembic import op
import sqlalchemy as sa

revision = "0011_day6_wedding_orders"
down_revision = "0010_day6_pricing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    uid = sa.Uuid()
    money = sa.Numeric(12, 2).with_variant(sa.BigInteger(), "sqlite")
    timestamp = sa.DateTime(timezone=True)
    op.add_column("sales", sa.Column("advance_applied", money))
    op.create_table(
        "retail_orders",
        sa.Column("id", uid, primary_key=True),
        sa.Column("quotation_reference", sa.String(40), unique=True, nullable=False),
        sa.Column("order_reference", sa.String(40), unique=True),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("customer_id", uid, sa.ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("customer_snapshot", sa.JSON(), nullable=False),
        sa.Column("totals_snapshot", sa.JSON(), nullable=False),
        sa.Column("tax_snapshot", sa.JSON(), nullable=False),
        sa.Column("total_amount", money, nullable=False),
        sa.Column("valid_through", sa.Date(), nullable=False),
        sa.Column("delivery_date", sa.Date()), sa.Column("event_date", sa.Date()),
        sa.Column("notes", sa.String(500), nullable=False),
        sa.Column("pricing_approval_reason", sa.String(500)),
        sa.Column("created_by_id", uid, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", timestamp, nullable=False),
        sa.Column("completed_sale_id", uid, sa.ForeignKey("sales.id", ondelete="RESTRICT"), unique=True),
        sa.CheckConstraint("status IN ('DRAFT','CONFIRMED','READY','COMPLETED','CANCELLED')", name="ck_order_status"),
        sa.CheckConstraint("(status = 'COMPLETED') = (completed_sale_id IS NOT NULL)", name="ck_order_completed_invoice"),
    )
    for column in ("status", "customer_id", "delivery_date"):
        op.create_index("ix_retail_orders_" + column, "retail_orders", [column])
    op.create_table(
        "order_items",
        sa.Column("order_id", uid, sa.ForeignKey("retail_orders.id", ondelete="RESTRICT"), primary_key=True),
        sa.Column("product_id", uid, sa.ForeignKey("products.id", ondelete="RESTRICT"), primary_key=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", money, nullable=False),
        sa.Column("product_snapshot", sa.JSON(), nullable=False),
        sa.Column("amounts_snapshot", sa.JSON(), nullable=False),
        sa.CheckConstraint("quantity > 0 AND unit_price > 0", name="ck_order_item_value"),
    )
    op.create_index("ix_order_items_product_id", "order_items", ["product_id"])
    op.create_table(
        "order_tenders",
        sa.Column("payment_id", uid, sa.ForeignKey("payments.id", ondelete="RESTRICT"), primary_key=True),
        sa.Column("order_id", uid, sa.ForeignKey("retail_orders.id", ondelete="RESTRICT"), nullable=False),
    )
    op.create_index("ix_order_tenders_order_id", "order_tenders", ["order_id"])
    op.create_table(
        "order_events",
        sa.Column("id", uid, primary_key=True),
        sa.Column("order_id", uid, sa.ForeignKey("retail_orders.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("event", sa.String(30), nullable=False),
        sa.Column("note", sa.String(500), nullable=False),
        sa.Column("actor_id", uid, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("recorded_at", timestamp, nullable=False),
    )
    op.create_index("ix_order_events_order_id", "order_events", ["order_id"])
    bind = op.get_bind()
    posted = ("order_items", "order_tenders", "order_events")
    if bind.dialect.name == "sqlite":
        for table in posted:
            for action in ("UPDATE", "DELETE"):
                op.execute(f"CREATE TRIGGER immutable_{table}_{action.lower()} BEFORE {action} ON {table} "
                           "BEGIN SELECT RAISE(ABORT, 'Order snapshots and history are immutable'); END")
        op.execute("CREATE TRIGGER exact_order_money BEFORE INSERT ON retail_orders WHEN typeof(NEW.total_amount) <> 'integer' "
                   "BEGIN SELECT RAISE(ABORT, 'Order balances must use integer paise'); END")
        op.execute("CREATE TRIGGER exact_order_item_money BEFORE INSERT ON order_items WHEN typeof(NEW.unit_price) <> 'integer' "
                   "BEGIN SELECT RAISE(ABORT, 'Order prices must use integer paise'); END")
    else:
        for table in ("retail_orders", *posted):
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            for role in ("anon", "authenticated"):
                if bind.execute(sa.text("SELECT 1 FROM pg_roles WHERE rolname=:name"), {"name": role}).scalar():
                    op.execute(f'REVOKE ALL ON TABLE {table} FROM "{role}"')
        for table in posted:
            op.execute(f"CREATE TRIGGER immutable_{table} BEFORE UPDATE OR DELETE ON {table} "
                       "FOR EACH ROW EXECUTE FUNCTION protect_financial_record()")


def downgrade() -> None:
    raise RuntimeError("Use a verified pre-upgrade backup to return to an earlier schema.")
