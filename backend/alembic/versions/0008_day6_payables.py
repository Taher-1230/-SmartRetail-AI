"""Add payable tracking without assigning historical payment status."""

from alembic import op
import sqlalchemy as sa

revision = "0008_day6_payables"
down_revision = "0007_day6_receivables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("purchases", sa.Column("finance_recorded", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("purchases", sa.Column("payment_due_date", sa.Date(), nullable=True))
    op.create_index("ix_purchases_due_supplier", "purchases", ["payment_due_date", "supplier_id"])

    sqlite = op.get_bind().dialect.name == "sqlite"
    conditions = {
        "purchases": "OLD.finance_recorded",
        "purchase_items": "EXISTS (SELECT 1 FROM purchases WHERE id = OLD.purchase_id AND finance_recorded)",
    }
    for table, condition in conditions.items():
        if sqlite:
            for action in ("UPDATE", "DELETE"):
                op.execute(
                    f"CREATE TRIGGER seal_{table}_{action.lower()} BEFORE {action} ON {table} WHEN {condition} "
                    "BEGIN SELECT RAISE(ABORT, 'Confirmed purchase financial records are immutable'); END"
                )
        else:
            op.execute(f"""
                CREATE FUNCTION seal_{table}() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN
                    IF {condition} THEN
                        RAISE EXCEPTION 'Confirmed purchase financial records are immutable';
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


def downgrade() -> None:
    raise RuntimeError("Use a verified pre-upgrade backup to return to an earlier schema.")
