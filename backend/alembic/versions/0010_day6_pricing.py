"""Store authorized price policy and immutable sale price selection data."""

from alembic import op
import sqlalchemy as sa

revision = "0010_day6_pricing"
down_revision = "0009_day6_cash_expenses"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    sqlite = bind.dialect.name == "sqlite"
    money = sa.Numeric(12, 2).with_variant(sa.BigInteger(), "sqlite")
    for column in ("mrp", "wholesale_price"):
        op.add_column("products", sa.Column(column, money))
    op.add_column("products", sa.Column("wholesale_min_quantity", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("financial_settings", sa.Column(
        "employee_discount_limit_percent", money, nullable=False, server_default=sa.text("5000" if sqlite else "50.00"),
    ))
    op.add_column("sales", sa.Column("pricing_approval_reason", sa.String(500)))
    op.add_column("sale_items", sa.Column("price_source_snapshot", sa.String(16)))
    op.create_table(
        "product_price_tiers",
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id", ondelete="RESTRICT"), primary_key=True),
        sa.Column("minimum_quantity", sa.Integer(), primary_key=True),
        sa.Column("unit_price", money, nullable=False),
        sa.CheckConstraint("minimum_quantity > 0 AND unit_price > 0 AND CAST(unit_price AS TEXT) <> 'NaN'", name="ck_price_tier_amount"),
    )
    if sqlite:
        op.execute("CREATE TRIGGER exact_price_tier BEFORE INSERT ON product_price_tiers WHEN typeof(NEW.unit_price) <> 'integer' "
                   "BEGIN SELECT RAISE(ABORT, 'Price tiers must use integer paise'); END")
    else:
        op.execute("ALTER TABLE product_price_tiers ENABLE ROW LEVEL SECURITY")
        for role in ("anon", "authenticated"):
            if bind.execute(sa.text("SELECT 1 FROM pg_roles WHERE rolname=:name"), {"name": role}).scalar():
                op.execute(f'REVOKE ALL ON TABLE product_price_tiers FROM "{role}"')


def downgrade() -> None:
    raise RuntimeError("Use a verified pre-upgrade backup to return to an earlier schema.")
