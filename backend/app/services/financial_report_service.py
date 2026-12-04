from datetime import date
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.finance import JournalEntry, JournalPosting
from app.models.operations import Expense
from app.models.purchase import Purchase
from app.models.sale import Sale
from app.schemas.operations import ExpenseCategoryTotal, FinancialReport, TenderFlow
from app.services import cash_register_service, inventory_service, payable_service, receivable_service
from app.services.journal_service import TENDER_ACCOUNTS, get_financial_settings
from app.utils.business_time import business_date
from app.utils.errors import ApiError
from app.utils.money import raw_money_expr, raw_sum_money, sum_money_to_decimal

ZERO = Decimal("0.00")


def _aging_bucket(due: date | None, today: date) -> str:
    if due is None:
        return "No due date"
    late = (today - due).days
    if late <= 0:
        return "Current"
    if late <= 30:
        return "1–30 days"
    if late <= 60:
        return "31–60 days"
    return "61+ days"


def report(db: Session, start: date | None, end: date | None) -> FinancialReport:
    today = business_date()
    if end is None:
        end = today
    if start is None:
        start = end
    if start > end:
        raise ApiError(422, "The start date must be on or before the end date.", "INVALID_DATE_RANGE")

    demo = get_settings().active_env == "demo"
    scope = JournalEntry.is_demo.is_(demo)
    period = [scope, JournalEntry.effective_date >= start, JournalEntry.effective_date <= end]

    def net(account: str, *, dated: bool = True) -> Decimal:
        return receivable_service.account_movement(db, account, *(period if dated else [scope]))

    revenue = -net("REVENUE")
    cogs = net("COGS")
    expense = net("OPERATING_EXPENSE")
    dialect = db.get_bind().dialect.name

    def tender_flow(method: str, account: str) -> TenderFlow:
        raw_received, raw_paid = db.execute(select(
            func.sum(raw_money_expr(JournalPosting.amount, dialect)).filter(JournalPosting.debit_account == account),
            func.sum(raw_money_expr(JournalPosting.amount, dialect)).filter(JournalPosting.credit_account == account),
        ).join(JournalEntry, JournalPosting.entry_id == JournalEntry.id).where(
            *period, or_(JournalPosting.debit_account == account, JournalPosting.credit_account == account),
        )).one()
        return TenderFlow(
            method=method, received=sum_money_to_decimal(dialect, raw_received),
            paid=sum_money_to_decimal(dialect, raw_paid),
        )

    cash_enabled = get_financial_settings(db).cash_tracking_enabled
    active = cash_register_service.active_session(db) if cash_enabled else None
    inventory = inventory_service.get_inventory_overview(db, include_cost=True, exclude_demo=not demo, include_inactive=True).summary
    categories: dict[str, Decimal] = {}
    expense_rows = db.scalars(select(Expense).join(JournalEntry).where(*period, Expense.kind == "OPERATING"))
    for row in expense_rows:
        categories[row.category.name] = categories.get(row.category.name, ZERO) + (-row.amount if row.reverses_id else row.amount)

    receivable_aging: dict[str, Decimal] = {}
    for sale in db.scalars(select(Sale).where(Sale.finance_recorded.is_(True), Sale.customer_id.is_not(None), Sale.is_demo.is_(demo))):
        balance = receivable_service.sale_settlement(db, sale).outstanding
        if balance:
            bucket = _aging_bucket(sale.payment_due_date, today)
            receivable_aging[bucket] = receivable_aging.get(bucket, ZERO) + balance
    receivables = net("RECEIVABLE", dated=False)
    unallocated_aging = receivables - sum(receivable_aging.values(), ZERO)
    if unallocated_aging:
        receivable_aging["Verified opening balances"] = unallocated_aging

    payable_aging: dict[str, Decimal] = {}
    unknown = 0
    for purchase in db.scalars(select(Purchase).where(Purchase.status == "CONFIRMED")):
        settlement = payable_service.purchase_settlement(db, purchase)
        if settlement.status == "UNKNOWN":
            unknown += 1
        elif settlement.outstanding:
            bucket = _aging_bucket(settlement.due_date, today)
            payable_aging[bucket] = payable_aging.get(bucket, ZERO) + settlement.outstanding

    total = sum_money_to_decimal(dialect, db.scalar(select(raw_sum_money(JournalPosting.amount, dialect)).join(
        JournalEntry, JournalPosting.entry_id == JournalEntry.id,
    ).where(*period)))
    return FinancialReport(
        start=start, end=end, revenue=revenue, cost_of_goods_sold=cogs, gross_profit=revenue-cogs,
        operating_expenses=expense, estimated_operating_profit=revenue-cogs-expense,
        capital_expenses=net("CAPITAL_EXPENSE"), sales_tax=-net("SALES_TAX"), purchase_tax=net("PURCHASE_TAX"),
        receivables=receivables, payables=-net("PAYABLE", dated=False), refund_payable=-net("REFUND_DUE", dated=False),
        customer_advances=-net("ADVANCES", dated=False), inventory_units=inventory.total_units, inventory_valuation=inventory.cost_value or ZERO,
        expected_physical_cash=cash_register_service.expected_cash(db, active) if active else None,
        cash_tracking_enabled=cash_enabled, journal_debits=total, journal_credits=total,
        unreconciled_purchases=unknown, tenders=[tender_flow(method, account) for method, account in TENDER_ACCOUNTS.items()],
        expense_categories=[ExpenseCategoryTotal(name=name, amount=amount) for name, amount in sorted(categories.items())],
        receivable_aging=receivable_aging, payable_aging=payable_aging,
    )
