from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.config import get_settings
from app.models.finance import JournalEntry, JournalPosting, LegacyReconciliation, PaymentAllocation
from app.models.operations import Expense
from app.models.order import RetailOrder
from app.models.product import Product
from app.models.purchase import Purchase
from app.models.sale import Sale
from app.models.sales_return import SalesReturn
from app.schemas.operations import DeliveryReportRow, ExpenseCategoryTotal, FinancialReport, SalesSegment, TenderFlow
from app.services import cash_register_service, receivable_service
from app.services.journal_service import TENDER_ACCOUNTS, get_financial_settings
from app.utils.business_time import business_date, business_range
from app.utils.errors import ApiError
from app.utils.money import q2, raw_money_expr, raw_sum_money, sum_money_to_decimal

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


def _allocated_by(column, dialect: str):
    return select(column.label("source_id"), raw_sum_money(PaymentAllocation.amount, dialect).label("paid")).where(
        column.is_not(None),
    ).group_by(column).subquery()


def _receivable_aging(db: Session, today: date, demo: bool, dialect: str) -> dict[str, Decimal]:
    paid = _allocated_by(PaymentAllocation.sale_id, dialect)
    reduced = select(
        SalesReturn.sale_id, raw_sum_money(SalesReturn.receivable_reduction, dialect).label("amount"),
    ).group_by(SalesReturn.sale_id).subquery()
    outstanding = (raw_money_expr(Sale.total_amount, dialect)
                   - func.coalesce(raw_money_expr(Sale.advance_applied, dialect), 0)
                   - func.coalesce(paid.c.paid, 0) - func.coalesce(reduced.c.amount, 0))
    rows = db.execute(select(
        Sale.payment_due_date, raw_sum_money(outstanding, dialect),
    ).outerjoin(paid, paid.c.source_id == Sale.id).outerjoin(reduced, reduced.c.sale_id == Sale.id).where(
        Sale.finance_recorded.is_(True), Sale.customer_id.is_not(None), Sale.is_demo.is_(demo), outstanding != 0,
    ).group_by(Sale.payment_due_date))
    aging: dict[str, Decimal] = {}
    for due, value in rows:
        bucket = _aging_bucket(due, today)
        aging[bucket] = aging.get(bucket, ZERO) + sum_money_to_decimal(dialect, value)
    return aging


def _payable_aging(db: Session, today: date, dialect: str) -> tuple[dict[str, Decimal], int]:
    paid = _allocated_by(PaymentAllocation.purchase_id, dialect)
    revision = aliased(LegacyReconciliation)
    latest = select(revision.id).where(revision.purchase_id == Purchase.id).order_by(
        revision.revision.desc(),
    ).limit(1).scalar_subquery().correlate(Purchase)
    unknown = Purchase.finance_recorded.is_(False) & or_(
        LegacyReconciliation.id.is_(None), LegacyReconciliation.status == "REVERSED",
    )
    initial = case(
        (Purchase.finance_recorded.is_(True), raw_money_expr(Purchase.total_amount, dialect)),
        else_=raw_money_expr(LegacyReconciliation.outstanding, dialect),
    )
    outstanding = initial - func.coalesce(paid.c.paid, 0)
    rows = db.execute(select(
        unknown, Purchase.payment_due_date, func.count(), raw_sum_money(outstanding, dialect),
    ).outerjoin(LegacyReconciliation, LegacyReconciliation.id == latest).outerjoin(
        paid, paid.c.source_id == Purchase.id,
    ).where(Purchase.status == "CONFIRMED", or_(unknown, outstanding != 0)).group_by(
        unknown, Purchase.payment_due_date,
    ))
    aging: dict[str, Decimal] = {}
    unreconciled = 0
    for unknown_status, due, count, value in rows:
        if unknown_status:
            unreconciled += count
        else:
            bucket = _aging_bucket(due, today)
            aging[bucket] = aging.get(bucket, ZERO) + sum_money_to_decimal(dialect, value)
    return aging, unreconciled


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
    stock_query = select(Product.stock_quantity, Product.purchase_price_exact, Product.purchase_price)
    if not demo:
        stock_query = stock_query.where(Product.is_demo.is_(False))
    inventory_units = 0
    inventory_value = ZERO
    for units, exact, legacy in db.execute(stock_query):
        inventory_units += units
        inventory_value += units * (exact or legacy)
    categories: dict[str, Decimal] = {}
    expense_rows = db.scalars(select(Expense).join(JournalEntry).where(*period, Expense.kind == "OPERATING"))
    for row in expense_rows:
        categories[row.category.name] = categories.get(row.category.name, ZERO) + (-row.amount if row.reverses_id else row.amount)

    receivable_aging = _receivable_aging(db, today, demo, dialect)
    receivables = net("RECEIVABLE", dated=False)
    unallocated_aging = receivables - sum(receivable_aging.values(), ZERO)
    if unallocated_aging:
        receivable_aging["Verified opening balances"] = unallocated_aging

    payable_aging, unknown = _payable_aging(db, today, dialect)
    first, after = business_range(start, end)
    historical_sales = db.scalar(select(func.count()).select_from(Sale).where(
        Sale.is_demo.is_(demo), Sale.finance_recorded.is_(False),
        Sale.created_at >= first, Sale.created_at < after,
    ))

    total = sum_money_to_decimal(dialect, db.scalar(select(raw_sum_money(JournalPosting.amount, dialect)).join(
        JournalEntry, JournalPosting.entry_id == JournalEntry.id,
    ).where(*period)))
    amount = raw_money_expr(JournalPosting.amount, dialect)
    signed_sales = case((JournalPosting.credit_account == "REVENUE", amount), else_=-amount)
    customer_type = func.coalesce(Sale.customer_type_snapshot, "RETAIL")
    segments = db.execute(
        select(customer_type, raw_sum_money(signed_sales, dialect)).select_from(JournalPosting)
        .join(JournalEntry, JournalPosting.entry_id == JournalEntry.id)
        .outerjoin(SalesReturn, (JournalEntry.source_type == "SALE_RETURN") & (SalesReturn.id == JournalEntry.source_id))
        .join(Sale, Sale.id == case(
            (JournalEntry.source_type == "SALE", JournalEntry.source_id), else_=SalesReturn.sale_id,
        ))
        .where(*period, or_(JournalPosting.debit_account == "REVENUE", JournalPosting.credit_account == "REVENUE"))
        .group_by(customer_type).order_by(customer_type)
    ).all()
    deliveries = db.scalars(select(RetailOrder).where(
        RetailOrder.status.in_(("CONFIRMED", "READY")), RetailOrder.is_demo.is_(demo),
        RetailOrder.delivery_date >= today, RetailOrder.delivery_date <= today + timedelta(days=30),
    ).order_by(RetailOrder.delivery_date, RetailOrder.order_reference).limit(100)).all()
    return FinancialReport(
        sales_segments=[SalesSegment(customer_type=kind, revenue=sum_money_to_decimal(dialect, value)) for kind, value in segments],
        upcoming_deliveries=[
            DeliveryReportRow(id=row.id, reference=row.order_reference, delivery_date=row.delivery_date,
                              status=row.status, customer=row.customer_snapshot["name"]) for row in deliveries
        ],
        start=start, end=end, revenue=revenue, cost_of_goods_sold=cogs, gross_profit=revenue-cogs,
        operating_expenses=expense, estimated_operating_profit=revenue-cogs-expense,
        capital_expenses=net("CAPITAL_EXPENSE"), sales_tax=-net("SALES_TAX"), purchase_tax=net("PURCHASE_TAX"),
        receivables=receivables, payables=-net("PAYABLE", dated=False), refund_payable=-net("REFUND_DUE", dated=False),
        customer_advances=-net("ADVANCES", dated=False), inventory_units=inventory_units, inventory_valuation=q2(inventory_value),
        expected_physical_cash=cash_register_service.expected_cash(db, active) if active else None,
        cash_tracking_enabled=cash_enabled, journal_debits=total, journal_credits=total,
        historical_sales_count=historical_sales, unreconciled_purchases=unknown,
        tenders=[tender_flow(method, account) for method, account in TENDER_ACCOUNTS.items()],
        expense_categories=[ExpenseCategoryTotal(name=name, amount=amount) for name, amount in sorted(categories.items())],
        receivable_aging=receivable_aging, payable_aging=payable_aging,
    )
