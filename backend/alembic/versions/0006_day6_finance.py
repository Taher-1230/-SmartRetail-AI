"""Day 6 financial foundation.

Revision ID: 0006_day6_finance
Revises: 0005_day5_sqlite_and_offline_ops
"""

from alembic import op
import sqlalchemy as sa

revision = "0006_day6_finance"
down_revision = "0005_day5_sqlite_and_offline_ops"
branch_labels = None
depends_on = None

TABLES = (
    "customers", "financial_settings", "financial_requests", "journal_entries",
    "journal_postings", "legacy_reconciliations", "payments", "payment_allocations",
)
IMMUTABLE = tuple(name for name in TABLES if name not in ("customers", "financial_settings"))
SQLITE_MONEY = {
    "customers": ("credit_limit",),
    "financial_settings": ("default_credit_limit",),
    "journal_postings": ("amount",),
    "legacy_reconciliations": ("outstanding",),
    "payments": ("amount", "cash_tendered", "change_returned"),
    "payment_allocations": ("amount",),
}


def _protect_financial_records() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("""
            CREATE FUNCTION protect_financial_record() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP <> 'INSERT' THEN
                    RAISE EXCEPTION 'Posted financial records are immutable';
                END IF;
                IF TG_TABLE_NAME = 'journal_entries' THEN
                    IF NOT EXISTS (SELECT 1 FROM journal_postings WHERE entry_id = NEW.id) THEN
                        RAISE EXCEPTION 'A journal entry requires postings';
                    END IF;
                ELSIF TG_TABLE_NAME = 'journal_postings' THEN
                    IF EXISTS (SELECT 1 FROM journal_entries WHERE id = NEW.entry_id) THEN
                        RAISE EXCEPTION 'A posted journal entry is closed';
                    END IF;
                END IF;
                RETURN NEW;
            END;
            $$
        """)
        for table in IMMUTABLE:
            events = "INSERT OR UPDATE OR DELETE" if table in ("journal_entries", "journal_postings") else "UPDATE OR DELETE"
            op.execute(f"CREATE TRIGGER immutable_{table} BEFORE {events} ON {table} "
                       "FOR EACH ROW EXECUTE FUNCTION protect_financial_record()")
            op.execute(f"CREATE TRIGGER sealed_{table} BEFORE TRUNCATE ON {table} "
                       "FOR EACH STATEMENT EXECUTE FUNCTION protect_financial_record()")
        for table in TABLES:
            op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
            for role in ("anon", "authenticated"):
                if bind.execute(sa.text("SELECT 1 FROM pg_roles WHERE rolname = :name"), {"name": role}).scalar():
                    op.execute(f'REVOKE ALL ON TABLE "{table}" FROM "{role}"')
        return

    for table in IMMUTABLE:
        for action in ("UPDATE", "DELETE"):
            op.execute(f"CREATE TRIGGER immutable_{table}_{action.lower()} BEFORE {action} ON {table} "
                       "BEGIN SELECT RAISE(ABORT, 'Posted financial records are immutable'); END")
    op.execute("""
        CREATE TRIGGER require_journal_postings BEFORE INSERT ON journal_entries
        WHEN NOT EXISTS (SELECT 1 FROM journal_postings WHERE entry_id = NEW.id)
        BEGIN SELECT RAISE(ABORT, 'A journal entry requires postings'); END
    """)
    op.execute("""
        CREATE TRIGGER prevent_append_to_journal BEFORE INSERT ON journal_postings
        WHEN EXISTS (SELECT 1 FROM journal_entries WHERE id = NEW.entry_id)
        BEGIN SELECT RAISE(ABORT, 'A posted journal entry is closed'); END
    """)
    for table, columns in SQLITE_MONEY.items():
        predicate = " OR ".join(f"typeof(NEW.{col}) NOT IN ('integer', 'null')" for col in columns)
        for action in ("INSERT", "UPDATE"):
            op.execute(f"CREATE TRIGGER exact_{table}_{action.lower()} BEFORE {action} ON {table} "
                       f"WHEN {predicate} BEGIN SELECT RAISE(ABORT, 'Money must use integer paise'); END")


def upgrade() -> None:
    op.create_table('customers',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('reference', sa.String(length=40), nullable=False),
    sa.Column('name', sa.String(length=150), nullable=False),
    sa.Column('phone', sa.String(length=20), nullable=False),
    sa.Column('alternate_phone', sa.String(length=20), nullable=True),
    sa.Column('email', sa.String(length=255), nullable=True),
    sa.Column('address', sa.String(length=400), nullable=False),
    sa.Column('gstin', sa.String(length=15), nullable=True),
    sa.Column('notes', sa.String(length=500), nullable=False),
    sa.Column('customer_type', sa.String(length=12), nullable=False),
    sa.Column('credit_policy', sa.String(length=16), nullable=False),
    sa.Column('credit_limit', sa.Numeric(12, 2).with_variant(sa.BigInteger(), "sqlite"), nullable=True),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("credit_policy IN ('DISABLED', 'UNLIMITED', 'FIXED_LIMIT', 'ADMIN_APPROVAL') AND ((credit_policy = 'FIXED_LIMIT' AND credit_limit IS NOT NULL AND credit_limit > 0) OR (credit_policy <> 'FIXED_LIMIT' AND credit_limit IS NULL))", name='ck_customer_credit_policy'),
    sa.CheckConstraint("customer_type IN ('RETAIL', 'WHOLESALE')", name='ck_customer_type'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('reference')
    )
    op.create_index(op.f('ix_customers_alternate_phone'), 'customers', ['alternate_phone'], unique=False)
    op.create_index(op.f('ix_customers_name'), 'customers', ['name'], unique=False)
    op.create_index(op.f('ix_customers_phone'), 'customers', ['phone'], unique=False)
    op.create_table('financial_requests',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('environment', sa.String(length=16), nullable=False),
    sa.Column('operation', sa.String(length=40), nullable=False),
    sa.Column('request_key', sa.String(length=128), nullable=False),
    sa.Column('digest', sa.String(length=64), nullable=False),
    sa.Column('result_id', sa.Uuid(), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('environment', 'operation', 'request_key', name='uq_financial_request')
    )
    op.create_table('financial_settings',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('default_credit_policy', sa.String(length=16), nullable=False),
    sa.Column('default_credit_limit', sa.Numeric(12, 2).with_variant(sa.BigInteger(), "sqlite"), nullable=True),
    sa.Column('warn_duplicate_phone', sa.Boolean(), nullable=False),
    sa.Column('employee_credit_sales', sa.Boolean(), nullable=False),
    sa.Column('employee_collections', sa.Boolean(), nullable=False),
    sa.Column('updated_by_id', sa.Uuid(), nullable=True),
    sa.CheckConstraint("default_credit_policy IN ('DISABLED', 'UNLIMITED', 'FIXED_LIMIT', 'ADMIN_APPROVAL') AND ((default_credit_policy = 'FIXED_LIMIT' AND default_credit_limit IS NOT NULL AND default_credit_limit > 0) OR (default_credit_policy <> 'FIXED_LIMIT' AND default_credit_limit IS NULL))", name='ck_default_credit_policy'),
    sa.CheckConstraint('id = 1', name='ck_financial_settings_singleton'),
    sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('journal_entries',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('source_type', sa.String(length=32), nullable=False),
    sa.Column('source_id', sa.Uuid(), nullable=False),
    sa.Column('event_type', sa.String(length=36), nullable=False),
    sa.Column('effective_date', sa.Date(), nullable=False),
    sa.Column('recorded_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('actor_id', sa.Uuid(), nullable=False),
    sa.Column('customer_id', sa.Uuid(), nullable=True),
    sa.Column('supplier_id', sa.Uuid(), nullable=True),
    sa.Column('reverses_id', sa.Uuid(), nullable=True),
    sa.Column('note', sa.String(length=500), nullable=False),
    sa.Column('is_demo', sa.Boolean(), nullable=False),
    sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['reverses_id'], ['journal_entries.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['supplier_id'], ['suppliers.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('reverses_id'),
    sa.UniqueConstraint('source_type', 'source_id', 'event_type', name='uq_journal_source_event')
    )
    op.create_index('ix_journal_date_event', 'journal_entries', ['effective_date', 'event_type'], unique=False)
    op.create_index(op.f('ix_journal_entries_customer_id'), 'journal_entries', ['customer_id'], unique=False)
    op.create_index(op.f('ix_journal_entries_supplier_id'), 'journal_entries', ['supplier_id'], unique=False)
    op.create_table('journal_postings',
    sa.Column('entry_id', sa.Uuid(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('debit_account', sa.String(length=24), nullable=False),
    sa.Column('credit_account', sa.String(length=24), nullable=False),
    sa.Column('amount', sa.Numeric(12, 2).with_variant(sa.BigInteger(), "sqlite"), nullable=False),
    sa.CheckConstraint("debit_account IN ('CASH', 'UPI', 'CARD', 'BANK', 'RECEIVABLE', 'PAYABLE', 'REVENUE', 'SALES_TAX', 'INVENTORY', 'PURCHASE_TAX', 'COGS', 'REFUND_DUE', 'ADVANCES', 'OPERATING_EXPENSE', 'CAPITAL_EXPENSE', 'OWNER_EQUITY', 'OPENING_BALANCE', 'CASH_TRANSFER', 'COST_ROUNDING') AND credit_account IN ('CASH', 'UPI', 'CARD', 'BANK', 'RECEIVABLE', 'PAYABLE', 'REVENUE', 'SALES_TAX', 'INVENTORY', 'PURCHASE_TAX', 'COGS', 'REFUND_DUE', 'ADVANCES', 'OPERATING_EXPENSE', 'CAPITAL_EXPENSE', 'OWNER_EQUITY', 'OPENING_BALANCE', 'CASH_TRANSFER', 'COST_ROUNDING') AND debit_account <> credit_account", name='ck_journal_accounts'),
    sa.CheckConstraint("position > 0 AND amount > 0 AND CAST(amount AS TEXT) <> 'NaN'", name='ck_journal_amount_position'),
    sa.ForeignKeyConstraint(['entry_id'], ['journal_entries.id'], ondelete='RESTRICT', initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('entry_id', 'position')
    )
    op.create_table('legacy_reconciliations',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('target_key', sa.String(length=52), nullable=False),
    sa.Column('revision', sa.Integer(), nullable=False),
    sa.Column('customer_id', sa.Uuid(), nullable=True),
    sa.Column('purchase_id', sa.Uuid(), nullable=True),
    sa.Column('source_reference', sa.String(length=120), nullable=False),
    sa.Column('reason', sa.String(length=500), nullable=False),
    sa.Column('effective_date', sa.Date(), nullable=False),
    sa.Column('outstanding', sa.Numeric(12, 2).with_variant(sa.BigInteger(), "sqlite"), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('recorded_by_id', sa.Uuid(), nullable=False),
    sa.Column('supersedes_id', sa.Uuid(), nullable=True),
    sa.Column('recorded_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("outstanding >= 0 AND status IN ('PAID', 'PARTIAL', 'UNPAID', 'OPENING', 'REVERSED')", name='ck_reconciliation_status'),
    sa.CheckConstraint('(customer_id IS NOT NULL AND purchase_id IS NULL) OR (customer_id IS NULL AND purchase_id IS NOT NULL)', name='ck_reconciliation_target'),
    sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['purchase_id'], ['purchases.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['recorded_by_id'], ['users.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['supersedes_id'], ['legacy_reconciliations.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('supersedes_id'),
    sa.UniqueConstraint('target_key', 'revision', name='uq_reconciliation_revision')
    )
    op.create_index(op.f('ix_legacy_reconciliations_customer_id'), 'legacy_reconciliations', ['customer_id'], unique=False)
    op.create_index(op.f('ix_legacy_reconciliations_purchase_id'), 'legacy_reconciliations', ['purchase_id'], unique=False)
    op.create_table('payments',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('reference', sa.String(length=40), nullable=False),
    sa.Column('method', sa.String(length=16), nullable=False),
    sa.Column('direction', sa.String(length=3), nullable=False),
    sa.Column('purpose', sa.String(length=32), nullable=False),
    sa.Column('amount', sa.Numeric(12, 2).with_variant(sa.BigInteger(), "sqlite"), nullable=False),
    sa.Column('cash_tendered', sa.Numeric(12, 2).with_variant(sa.BigInteger(), "sqlite"), nullable=True),
    sa.Column('change_returned', sa.Numeric(12, 2).with_variant(sa.BigInteger(), "sqlite"), nullable=True),
    sa.Column('customer_id', sa.Uuid(), nullable=True),
    sa.Column('supplier_id', sa.Uuid(), nullable=True),
    sa.Column('recorded_by_id', sa.Uuid(), nullable=False),
    sa.Column('journal_entry_id', sa.Uuid(), nullable=False),
    sa.Column('recorded_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('note', sa.String(length=500), nullable=False),
    sa.CheckConstraint("amount > 0 AND direction IN ('IN', 'OUT')", name='ck_payment_direction_amount'),
    sa.CheckConstraint("method IN ('Cash', 'UPI', 'Card', 'BankTransfer')", name='ck_payment_method'),
    sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['journal_entry_id'], ['journal_entries.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['recorded_by_id'], ['users.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['supplier_id'], ['suppliers.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('journal_entry_id'),
    sa.UniqueConstraint('reference')
    )
    op.create_index(op.f('ix_payments_customer_id'), 'payments', ['customer_id'], unique=False)
    op.create_index(op.f('ix_payments_supplier_id'), 'payments', ['supplier_id'], unique=False)
    op.create_table('payment_allocations',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('payment_id', sa.Uuid(), nullable=False),
    sa.Column('sale_id', sa.Uuid(), nullable=True),
    sa.Column('purchase_id', sa.Uuid(), nullable=True),
    sa.Column('return_id', sa.Uuid(), nullable=True),
    sa.Column('reconciliation_id', sa.Uuid(), nullable=True),
    sa.Column('amount', sa.Numeric(12, 2).with_variant(sa.BigInteger(), "sqlite"), nullable=False),
    sa.CheckConstraint('(CASE WHEN sale_id IS NULL THEN 0 ELSE 1 END + CASE WHEN purchase_id IS NULL THEN 0 ELSE 1 END + CASE WHEN return_id IS NULL THEN 0 ELSE 1 END + CASE WHEN reconciliation_id IS NULL THEN 0 ELSE 1 END) = 1', name='ck_payment_allocation_target'),
    sa.CheckConstraint('amount > 0', name='ck_payment_allocation_amount'),
    sa.ForeignKeyConstraint(['payment_id'], ['payments.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['purchase_id'], ['purchases.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['reconciliation_id'], ['legacy_reconciliations.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['return_id'], ['sales_returns.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['sale_id'], ['sales.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_payment_allocations_payment_id'), 'payment_allocations', ['payment_id'], unique=False)
    op.create_index(op.f('ix_payment_allocations_purchase_id'), 'payment_allocations', ['purchase_id'], unique=False)
    op.create_index(op.f('ix_payment_allocations_reconciliation_id'), 'payment_allocations', ['reconciliation_id'], unique=False)
    op.create_index(op.f('ix_payment_allocations_return_id'), 'payment_allocations', ['return_id'], unique=False)
    op.create_index(op.f('ix_payment_allocations_sale_id'), 'payment_allocations', ['sale_id'], unique=False)
    if op.get_bind().dialect.name == "sqlite":
        op.execute("ALTER TABLE sales ADD COLUMN customer_id CHAR(32) REFERENCES customers (id) ON DELETE RESTRICT")
    else:
        op.add_column("sales", sa.Column("customer_id", sa.Uuid(), nullable=True))
        op.create_foreign_key("fk_sales_customer", "sales", "customers", ["customer_id"], ["id"], ondelete="RESTRICT")
    op.create_index("ix_sales_customer_id", "sales", ["customer_id"])
    for name, length in (("reference", 40), ("address", 400), ("gstin", 15), ("type", 12)):
        op.add_column("sales", sa.Column(f"customer_{name}_snapshot", sa.String(length), nullable=True))
    op.execute(
        "INSERT INTO financial_settings "
        "(id, default_credit_policy, warn_duplicate_phone, employee_credit_sales, employee_collections) "
        "VALUES (1, 'DISABLED', true, false, false)"
    )
    _protect_financial_records()


def downgrade() -> None:
    raise RuntimeError("Use a verified pre-upgrade backup to return to the 0.2.2 schema.")
