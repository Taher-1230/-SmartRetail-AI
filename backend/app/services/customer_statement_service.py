from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.finance import JournalEntry, LegacyReconciliation, Payment, PaymentAllocation
from app.models.sale import Sale
from app.models.sales_return import SalesReturn
from app.models.user import User
from app.schemas.finance import CustomerInvoice, CustomerReturn, CustomerStatement, OpeningBalance, PaymentRead
from app.services.customer_service import customer_read, get_customer
from app.services.journal_service import get_financial_settings
from app.services.receivable_service import allocated_amount, authorize_collection, customer_balance, sale_settlement
from app.utils.business_time import business_date
from app.utils.errors import ApiError


def customer_statement(
    db: Session, actor: User, customer_id: UUID, *, start: date | None, end: date | None,
) -> CustomerStatement:
    settings = get_financial_settings(db)
    authorize_collection(actor, settings)
    customer = get_customer(db, customer_id)
    is_demo = get_settings().active_env == "demo"
    sale_scope = [Sale.customer_id == customer_id, Sale.is_demo.is_(is_demo)]
    if start is not None and end is not None and start > end:
        raise ApiError(422, "The start date must be on or before the end date.", "INVALID_DATE_RANGE")

    today = business_date()
    overdue = Decimal("0.00")
    invoices = []
    for sale in db.scalars(select(Sale).where(*sale_scope).order_by(Sale.created_at.desc(), Sale.id)):
        settlement = sale_settlement(db, sale)
        late = bool(settlement.outstanding and settlement.due_date and settlement.due_date < today)
        if late:
            overdue += settlement.outstanding
        sold_on = business_date(sale.created_at)
        if (start is None or sold_on >= start) and (end is None or sold_on <= end):
            invoices.append(CustomerInvoice(
                id=sale.id, reference=sale.invoice_number, effective_date=sold_on, total=sale.total_amount,
                settlement=settlement, overdue=late, customer_type=sale.customer_type_snapshot,
            ))

    returns_query = select(SalesReturn).join(Sale, SalesReturn.sale_id == Sale.id).where(*sale_scope)
    returns = [
        CustomerReturn(
            id=row.id, sale_id=row.sale_id, reference=row.return_number,
            effective_date=business_date(row.created_at), total=row.total_refund,
            receivable_reduction=row.receivable_reduction,
        )
        for row in db.scalars(returns_query.order_by(SalesReturn.created_at.desc(), SalesReturn.id))
        if (start is None or business_date(row.created_at) >= start) and (end is None or business_date(row.created_at) <= end)
    ]
    payments_query = select(Payment).join(JournalEntry, Payment.journal_entry_id == JournalEntry.id).where(
        Payment.customer_id == customer_id, JournalEntry.is_demo.is_(is_demo),
    )
    if start is not None:
        payments_query = payments_query.where(JournalEntry.effective_date >= start)
    if end is not None:
        payments_query = payments_query.where(JournalEntry.effective_date <= end)
    payments = [
        PaymentRead.model_validate(row)
        for row in db.scalars(payments_query.order_by(Payment.recorded_at.desc(), Payment.id))
    ]

    opening_balances = []
    opening = db.scalar(select(LegacyReconciliation).where(
        LegacyReconciliation.customer_id == customer_id,
    ).order_by(LegacyReconciliation.revision.desc()).limit(1))
    if opening and opening.status == "OPENING":
        received = allocated_amount(db, PaymentAllocation.reconciliation_id == opening.id)
        opening_balances.append(OpeningBalance(
            id=opening.id, effective_date=opening.effective_date, reference=opening.source_reference,
            original_amount=opening.outstanding, outstanding=opening.outstanding - received,
        ))
    return CustomerStatement(
        customer=customer_read(customer, actor, settings), outstanding=customer_balance(db, customer.id, is_demo=is_demo),
        overdue=overdue, invoices=invoices, returns=returns, payments=payments, opening_balances=opening_balances,
        sales_total=sum((row.total for row in invoices), Decimal("0.00")),
        returns_total=sum((row.total for row in returns), Decimal("0.00")),
    )
