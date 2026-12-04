"""Record classified expenses and optional physical cash sessions."""

import uuid

from alembic import op
import sqlalchemy as sa

revision = "0009_day6_cash_expenses"
down_revision = "0008_day6_payables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    sqlite = bind.dialect.name == "sqlite"
    for name in ("cash_tracking_enabled", "employee_cash_register", "employee_expenses"):
        op.add_column("financial_settings", sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.false()))
    uid = sa.Uuid()
    money = sa.Numeric(12, 2).with_variant(sa.BigInteger(), "sqlite")
    op.create_table(
        "cash_sessions",
        sa.Column("id", uid, primary_key=True),
        sa.Column("open_key", sa.Integer(), unique=True),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("opened_by_id", uid, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("opening_balance", money, nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.Column("closed_by_id", uid, sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("expected_cash", money),
        sa.Column("actual_cash", money),
        sa.Column("closing_note", sa.String(500), nullable=False),
        sa.CheckConstraint("opening_balance >= 0", name="ck_cash_opening_balance"),
        sa.CheckConstraint(
            "(closed_at IS NULL AND open_key IS NOT NULL AND open_key = 1 AND closed_by_id IS NULL"
            " AND expected_cash IS NULL AND actual_cash IS NULL) OR (closed_at IS NOT NULL AND open_key IS NULL"
            " AND closed_by_id IS NOT NULL AND expected_cash IS NOT NULL AND actual_cash IS NOT NULL AND actual_cash >= 0)",
            name="ck_cash_session_lifecycle",
        ),
    )
    op.create_index("ix_cash_sessions_business_date", "cash_sessions", ["business_date"])
    for column in ("cash_session_id", "adjusts_session_id"):
        if sqlite:
            op.execute(f"ALTER TABLE journal_entries ADD COLUMN {column} CHAR(32) REFERENCES cash_sessions (id) ON DELETE RESTRICT")
        else:
            op.add_column("journal_entries", sa.Column(column, uid))
            op.create_foreign_key(f"fk_journal_{column}", "journal_entries", "cash_sessions", [column], ["id"], ondelete="RESTRICT")
        op.create_index(f"ix_journal_entries_{column}", "journal_entries", [column])

    op.create_table(
        "expense_categories",
        sa.Column("id", uid, primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("normalized_name", sa.String(200), unique=True, nullable=False),
    )
    names = ("Rent", "Electricity", "Salaries", "Transportation", "Packaging", "Maintenance", "Marketing", "Internet and telephone", "Miscellaneous")
    categories = sa.table("expense_categories", sa.column("id", uid), sa.column("name", sa.String()), sa.column("normalized_name", sa.String()))
    op.bulk_insert(categories, [
        {"id": uuid.uuid5(uuid.NAMESPACE_URL, f"smartretail-expense-category/{name}"), "name": name, "normalized_name": name.casefold()}
        for name in names
    ])
    op.create_table(
        "expenses",
        sa.Column("id", uid, primary_key=True), sa.Column("reference", sa.String(40), unique=True, nullable=False),
        sa.Column("category_id", uid, sa.ForeignKey("expense_categories.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False), sa.Column("amount", money, nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False), sa.Column("method", sa.String(16), nullable=False),
        sa.Column("payee", sa.String(150), nullable=False), sa.Column("description", sa.String(500), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recorded_by_id", uid, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("journal_entry_id", uid, sa.ForeignKey("journal_entries.id", ondelete="RESTRICT"), unique=True, nullable=False),
        sa.Column("reverses_id", uid, sa.ForeignKey("expenses.id", ondelete="RESTRICT"), unique=True),
        sa.CheckConstraint("amount > 0 AND CAST(amount AS TEXT) <> 'NaN'", name="ck_expense_amount"),
        sa.CheckConstraint("kind IN ('OPERATING', 'CAPITAL')", name="ck_expense_kind"),
        sa.CheckConstraint("method IN ('Cash', 'UPI', 'Card', 'BankTransfer')", name="ck_expense_method"),
    )
    op.create_index("ix_expenses_category_id", "expenses", ["category_id"])
    op.create_index("ix_expenses_effective_date", "expenses", ["effective_date"])
    if sqlite:
        for action in ("UPDATE", "DELETE"):
            op.execute(f"CREATE TRIGGER immutable_expenses_{action.lower()} BEFORE {action} ON expenses "
                       "BEGIN SELECT RAISE(ABORT, 'Posted expenses are immutable'); END")
        op.execute("CREATE TRIGGER exact_expenses_insert BEFORE INSERT ON expenses WHEN typeof(NEW.amount) <> 'integer' "
                   "BEGIN SELECT RAISE(ABORT, 'Money must use integer paise'); END")
        op.execute("CREATE TRIGGER cash_sessions_no_delete BEFORE DELETE ON cash_sessions "
                   "BEGIN SELECT RAISE(ABORT, 'Cash register history is immutable'); END")
        op.execute("""
            CREATE TRIGGER cash_sessions_only_close BEFORE UPDATE ON cash_sessions
            WHEN OLD.closed_at IS NOT NULL OR NEW.closed_at IS NULL OR OLD.id IS NOT NEW.id
            OR OLD.opened_at IS NOT NEW.opened_at OR OLD.opened_by_id IS NOT NEW.opened_by_id
            OR OLD.business_date IS NOT NEW.business_date OR OLD.opening_balance IS NOT NEW.opening_balance
            BEGIN SELECT RAISE(ABORT, 'Only an open cash session can be closed'); END
        """)
        for action in ("INSERT", "UPDATE"):
            op.execute(f"CREATE TRIGGER exact_cash_sessions_{action.lower()} BEFORE {action} ON cash_sessions "
                       "WHEN typeof(NEW.opening_balance) <> 'integer' OR typeof(NEW.expected_cash) NOT IN ('integer','null') "
                       "OR typeof(NEW.actual_cash) NOT IN ('integer','null') "
                       "BEGIN SELECT RAISE(ABORT, 'Money must use integer paise'); END")
    else:
        op.execute("CREATE TRIGGER immutable_expenses BEFORE UPDATE OR DELETE ON expenses "
                   "FOR EACH ROW EXECUTE FUNCTION protect_financial_record()")
        op.execute("""
            CREATE FUNCTION guard_cash_session() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP <> 'UPDATE' THEN
                    RAISE EXCEPTION 'Cash register history is immutable';
                END IF;
                IF OLD.closed_at IS NOT NULL OR NEW.closed_at IS NULL OR OLD.id IS DISTINCT FROM NEW.id
                    OR OLD.opened_at IS DISTINCT FROM NEW.opened_at OR OLD.opened_by_id IS DISTINCT FROM NEW.opened_by_id
                    OR OLD.business_date IS DISTINCT FROM NEW.business_date OR OLD.opening_balance IS DISTINCT FROM NEW.opening_balance THEN
                    RAISE EXCEPTION 'Only an open cash session can be closed';
                END IF;
                RETURN NEW;
            END;
            $$
        """)
        op.execute("CREATE TRIGGER guard_cash_session BEFORE UPDATE OR DELETE ON cash_sessions "
                   "FOR EACH ROW EXECUTE FUNCTION guard_cash_session()")
        for table in ("cash_sessions", "expense_categories", "expenses"):
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            for role in ("anon", "authenticated"):
                if bind.execute(sa.text("SELECT 1 FROM pg_roles WHERE rolname=:name"), {"name": role}).scalar():
                    op.execute(f'REVOKE ALL ON TABLE {table} FROM "{role}"')


def downgrade() -> None:
    raise RuntimeError("Use a verified pre-upgrade backup to return to an earlier schema.")
