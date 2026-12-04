"""Store receivable information and exact COGS snapshots for posted invoices."""

from alembic import op
import sqlalchemy as sa

revision = "0007_day6_receivables"
down_revision = "0006_day6_finance"
branch_labels = None
depends_on = None

SALE_METHODS = "payment_method IN ('Cash', 'UPI', 'Card', 'BankTransfer', 'Split', 'Credit')"
RETURN_METHODS = "refund_method IN ('Cash', 'UPI', 'Card', 'BankTransfer', 'Split', 'Pending', 'Receivable')"


def _allow_new_tenders() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        op.drop_constraint("ck_sales_payment_method", "sales", type_="check")
        op.create_check_constraint("ck_sales_payment_method", "sales", SALE_METHODS)
        op.drop_constraint("ck_sales_returns_refund_method", "sales_returns", type_="check")
        op.create_check_constraint("ck_sales_returns_refund_method", "sales_returns", RETURN_METHODS)
        return

    bind.exec_driver_sql("PRAGMA foreign_keys = OFF")
    if bind.exec_driver_sql("PRAGMA foreign_keys").scalar_one():
        raise RuntimeError("Foreign keys could not be suspended for the detached table migration.")
    bind.exec_driver_sql("BEGIN IMMEDIATE")
    try:
        for table, name, expression in (
            ("sales", "ck_sales_payment_method", SALE_METHODS),
            ("sales_returns", "ck_sales_returns_refund_method", RETURN_METHODS),
        ):
            with op.batch_alter_table(table, recreate="always") as batch:
                batch.drop_constraint(name, type_="check")
                batch.create_check_constraint(name, expression)
        if bind.exec_driver_sql("PRAGMA foreign_key_check").first() is not None:
            raise RuntimeError("Foreign keys failed verification after expanding tender methods.")
        bind.exec_driver_sql("COMMIT")
    except BaseException:
        bind.exec_driver_sql("ROLLBACK")
        raise
    finally:
        bind.exec_driver_sql("PRAGMA foreign_keys = ON")


def _seal_documents() -> None:
    sqlite = op.get_bind().dialect.name == "sqlite"
    conditions = {
        "sales": "OLD.finance_recorded",
        "sale_items": "EXISTS (SELECT 1 FROM sales WHERE id = OLD.sale_id AND finance_recorded)",
        "sales_returns": "OLD.receivable_reduction IS NOT NULL",
        "return_items": "EXISTS (SELECT 1 FROM sales_returns WHERE id = OLD.return_id AND receivable_reduction IS NOT NULL)",
    }
    for table, condition in conditions.items():
        if sqlite:
            for action in ("UPDATE", "DELETE"):
                op.execute(
                    f"CREATE TRIGGER seal_{table}_{action.lower()} BEFORE {action} ON {table} WHEN {condition} "
                    "BEGIN SELECT RAISE(ABORT, 'Posted sales and returns are immutable'); END"
                )
        else:
            op.execute(f"""
                CREATE FUNCTION seal_{table}() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN
                    IF {condition} THEN
                        RAISE EXCEPTION 'Posted sales and returns are immutable';
                    END IF;
                    IF TG_OP = 'DELETE' THEN
                        RETURN OLD;
                    END IF;
                    RETURN NEW;
                END
                $$
            """)
            op.execute(
                f"CREATE TRIGGER seal_{table} BEFORE UPDATE OR DELETE ON {table} "
                f"FOR EACH ROW EXECUTE FUNCTION seal_{table}()"
            )


def upgrade() -> None:
    _allow_new_tenders()
    money = sa.Numeric(12, 2).with_variant(sa.BigInteger(), "sqlite")
    wac = sa.Numeric(14, 4).with_variant(sa.BigInteger(), "sqlite")
    op.add_column("sales", sa.Column("finance_recorded", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("sales", sa.Column("payment_due_date", sa.Date(), nullable=True))
    op.add_column("sales", sa.Column("credit_override_reason", sa.String(500), nullable=True))
    if op.get_bind().dialect.name == "sqlite":
        op.execute("ALTER TABLE sales ADD COLUMN credit_approved_by_id CHAR(32) REFERENCES users (id) ON DELETE RESTRICT")
    else:
        op.add_column("sales", sa.Column("credit_approved_by_id", sa.Uuid(), nullable=True))
        op.create_foreign_key("fk_sales_credit_approver", "sales", "users", ["credit_approved_by_id"], ["id"], ondelete="RESTRICT")
    op.add_column("sale_items", sa.Column("unit_purchase_cost_exact", wac, nullable=True))
    op.add_column("sale_items", sa.Column("cost_total_snapshot", money, nullable=True))
    op.add_column("sales_returns", sa.Column("receivable_reduction", money, nullable=True))
    op.create_index("ix_sales_due_customer", "sales", ["payment_due_date", "customer_id"])
    _seal_documents()


def downgrade() -> None:
    raise RuntimeError("Use a verified pre-upgrade backup to return to an earlier schema.")
