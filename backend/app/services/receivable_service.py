"""Credit policy and settlement calculations inside the financial write boundary."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.finance import Customer, FinancialSettings, JournalEntry, JournalPosting, LegacyReconciliation, Payment, PaymentAllocation
from app.models.sale import Sale
from app.models.sales_return import SalesReturn
from app.models.user import User
from app.schemas.finance import CollectionInput, PaymentRead, RefundInput, SaleSettlement, TenderInput
from app.services import journal_service
from app.services.journal_service import Allocation, Posting
from app.utils.business_time import business_date
from app.utils.errors import ApiError
from app.utils.money import raw_money_expr, raw_sum_money, sum_money_to_decimal
from app.utils.security import TokenClaims

ZERO = Decimal("0.00")


def account_movement(db: Session, account: str, *conditions) -> Decimal:
    dialect = db.get_bind().dialect.name
    amount = raw_money_expr(JournalPosting.amount, dialect)
    signed = case((JournalPosting.debit_account == account, amount), else_=-amount)
    raw = db.scalar(select(raw_sum_money(signed, dialect)).join(
        JournalEntry, JournalPosting.entry_id == JournalEntry.id,
    ).where(((JournalPosting.debit_account == account) | (JournalPosting.credit_account == account)), *conditions))
    return sum_money_to_decimal(dialect, raw)


def customer_balance(db: Session, customer_id: UUID, *, is_demo: bool) -> Decimal:
    return account_movement(
        db, "RECEIVABLE", JournalEntry.customer_id == customer_id, JournalEntry.is_demo.is_(is_demo),
    )


def allocated_amount(db: Session, *conditions) -> Decimal:
    dialect = db.get_bind().dialect.name
    result = db.scalar(select(raw_sum_money(PaymentAllocation.amount, dialect)).where(*conditions))
    return sum_money_to_decimal(dialect, result)


def sale_settlement(db: Session, sale: Sale) -> SaleSettlement:
    if not sale.finance_recorded:
        return SaleSettlement(status="HISTORICAL")
    received = allocated_amount(db, PaymentAllocation.sale_id == sale.id) + (sale.advance_applied or ZERO)
    dialect = db.get_bind().dialect.name
    reduced = sum_money_to_decimal(dialect, db.scalar(
        select(raw_sum_money(SalesReturn.receivable_reduction, dialect)).where(SalesReturn.sale_id == sale.id)
    ))
    balance = sale.total_amount - received - reduced
    status = "PAID" if balance == ZERO else ("PARTIAL" if received > ZERO else "UNPAID")
    return SaleSettlement(
        status=status, received=received, receivable_reduction=reduced,
        outstanding=balance, due_date=sale.payment_due_date,
    )


def normalize_tenders(
    method: str | None, cash_received: Decimal | None, payments: list[TenderInput] | None, total: Decimal,
) -> list[TenderInput]:
    if payments is not None:
        if len({tender.method for tender in payments}) != len(payments):
            raise ApiError(422, "Enter each payment method once.", "DUPLICATE_TENDER")
        return payments
    if method is None:
        raise ApiError(422, "Select a payment method or enter a split or credit sale.", "TENDER_REQUIRED")
    if total == ZERO:
        return []
    if method == "Cash" and cash_received is not None and cash_received < total:
        raise ApiError(400, "Cash received is less than the bill total.", "INSUFFICIENT_CASH")
    return [TenderInput(method=method, amount=total, cash_tendered=cash_received if method == "Cash" else None)]


def approve_credit(
    db: Session, actor: User, settings: FinancialSettings, customer: Customer | None,
    outstanding: Decimal, due_date: date | None, reason: str | None, *, is_demo: bool,
) -> UUID | None:
    if outstanding < ZERO:
        raise ApiError(422, "Payments exceed the invoice total.", "OVERPAYMENT")
    if outstanding == ZERO:
        return None
    if due_date and due_date < business_date():
        raise ApiError(422, "The due date cannot precede the sale.", "INVALID_DUE_DATE")
    if customer is None:
        raise ApiError(422, "Select an existing customer for a credit sale.", "CUSTOMER_REQUIRED")
    if customer.credit_policy == "DISABLED":
        raise ApiError(403, "Credit is disabled for this customer.", "CREDIT_DISABLED")
    if actor.role != "admin" and not settings.employee_credit_sales:
        raise ApiError(403, "An administrator must enable employee credit sales.", "CREDIT_FORBIDDEN")
    needs_approval = customer.credit_policy == "ADMIN_APPROVAL"
    if customer.credit_policy == "FIXED_LIMIT":
        assert customer.credit_limit is not None
        needs_approval = customer_balance(db, customer.id, is_demo=is_demo) + outstanding > customer.credit_limit
    if needs_approval:
        if actor.role != "admin" or not reason:
            raise ApiError(409, "An administrator must record the reason to approve this credit sale.", "CREDIT_APPROVAL_REQUIRED")
        return actor.id
    return None


def post_sale(db: Session, sale: Sale, actor: User, tenders: list[TenderInput]) -> None:
    assert sale.taxable_amount is not None
    lines = [
        Posting("RECEIVABLE", "REVENUE", sale.taxable_amount),
        Posting("RECEIVABLE", "SALES_TAX", sale.tax_amount),
        Posting("COGS", "INVENTORY", sale.taxable_amount - sale.gross_profit),
    ]
    positive = [line for line in lines if line.amount != ZERO]
    if positive:
        journal_service.post_journal(
            db, source_type="SALE", source_id=sale.id, event_type="SALE_POSTED", actor=actor,
            effective_date=business_date(sale.created_at), customer_id=sale.customer_id,
            note=sale.credit_override_reason or "", postings=positive, is_demo=sale.is_demo,
        )
    for tender in tenders:
        journal_service.record_payment(
            db, actor=actor, tender=tender, direction="IN", purpose="SALE_TENDER",
            contra_account="RECEIVABLE", allocations=[Allocation(tender.amount, sale_id=sale.id)],
            customer_id=sale.customer_id, is_demo=sale.is_demo,
        )


def _remaining_opening(db: Session, customer_id: UUID, opening_id: UUID) -> Decimal:
    opening = db.get(LegacyReconciliation, opening_id)
    if opening is None or opening.customer_id != customer_id or opening.status != "OPENING":
        raise ApiError(404, "Verified opening balance not found.", "OPENING_NOT_FOUND")
    if db.scalar(select(LegacyReconciliation.id).where(LegacyReconciliation.supersedes_id == opening.id)):
        raise ApiError(409, "This opening balance was superseded.", "OPENING_SUPERSEDED")
    return opening.outstanding - allocated_amount(db, PaymentAllocation.reconciliation_id == opening.id)


def authorize_collection(actor: User, settings: FinancialSettings) -> None:
    if actor.role != "admin" and not settings.employee_collections:
        raise ApiError(403, "Employee collections are disabled.", "FORBIDDEN")


def record_collection(
    db: Session, customer_id: UUID, payload: CollectionInput, key: str, *, claims: TokenClaims,
) -> PaymentRead:
    def record(tx: Session, actor: User, _settings: FinancialSettings) -> UUID:
        if payload.sale_id:
            sale = tx.get(Sale, payload.sale_id, with_for_update=True, populate_existing=True)
            if sale is None or sale.customer_id != customer_id or not sale.finance_recorded:
                raise ApiError(404, "Outstanding invoice not found.", "INVOICE_NOT_FOUND")
            eligible = sale_settlement(tx, sale).outstanding
            is_demo = sale.is_demo
        else:
            assert payload.reconciliation_id is not None
            eligible = _remaining_opening(tx, customer_id, payload.reconciliation_id)
            is_demo = get_settings().active_env == "demo"
        if eligible is None or payload.tender.amount > eligible:
            raise ApiError(409, "Collection exceeds the eligible outstanding balance.", "OVERPAYMENT")
        payment = journal_service.record_payment(
            tx, actor=actor, tender=payload.tender, direction="IN", purpose="CUSTOMER_COLLECTION",
            contra_account="RECEIVABLE", customer_id=customer_id, note=payload.note, is_demo=is_demo,
            allocations=[Allocation(payload.tender.amount, sale_id=payload.sale_id, reconciliation_id=payload.reconciliation_id)],
        )
        return payment.id

    result = journal_service.run_financial_write(
        db, "CUSTOMER_COLLECTION", key, payload.model_copy(update={"customer_id": customer_id}),
        record, claims=claims, authorize=authorize_collection,
    )
    return PaymentRead.model_validate(db.get(Payment, result))


def post_return(db: Session, sale: Sale, ret: SalesReturn, actor: User, tenders: list[TenderInput]) -> None:
    assert ret.receivable_reduction is not None
    credit_revenue = min(ret.subtotal_refund, ret.receivable_reduction)
    credit_tax = ret.receivable_reduction - credit_revenue
    reversed_cost = ret.subtotal_refund - ret.profit_reversal
    lines = [
        Posting("REVENUE", "RECEIVABLE", credit_revenue),
        Posting("SALES_TAX", "RECEIVABLE", credit_tax),
        Posting("REVENUE", "REFUND_DUE", ret.subtotal_refund - credit_revenue),
        Posting("SALES_TAX", "REFUND_DUE", ret.tax_refund - credit_tax),
        Posting("INVENTORY", "COGS", reversed_cost),
    ]
    nonzero = [line for line in lines if line.amount != ZERO]
    if nonzero:
        journal_service.post_journal(
            db, source_type="SALE_RETURN", source_id=ret.id, event_type="RETURN_POSTED", actor=actor,
            effective_date=business_date(ret.created_at), customer_id=sale.customer_id,
            note=ret.reason, postings=nonzero, is_demo=sale.is_demo,
        )
    for tender in tenders:
        _refund_payment(db, sale, ret, actor, tender, ret.reason)


def _refund_payment(
    db: Session, sale: Sale, ret: SalesReturn, actor: User, tender: TenderInput, note: str,
) -> Payment:
    if tender.cash_tendered is not None:
        raise ApiError(422, "Record the amount handed back to the customer.", "INVALID_REFUND_TENDER")
    return journal_service.record_payment(
        db, actor=actor, tender=tender, direction="OUT", purpose="RETURN_REFUND",
        contra_account="REFUND_DUE", customer_id=sale.customer_id, note=note, is_demo=sale.is_demo,
        allocations=[Allocation(tender.amount, return_id=ret.id)],
    )


def record_refund(db: Session, return_id: UUID, payload: RefundInput, key: str, *, claims: TokenClaims) -> PaymentRead:
    def record(tx: Session, actor: User, _settings: FinancialSettings) -> UUID:
        ret = tx.get(SalesReturn, return_id, with_for_update=True, populate_existing=True)
        if ret is None or ret.receivable_reduction is None:
            raise ApiError(404, "Refundable return not found.", "REFUND_NOT_FOUND")
        eligible = ret.total_refund - ret.receivable_reduction - allocated_amount(
            tx, PaymentAllocation.return_id == ret.id,
        )
        if payload.tender.amount > eligible:
            raise ApiError(409, "Refund exceeds the remaining eligible amount.", "EXCESSIVE_REFUND")
        sale = tx.get(Sale, ret.sale_id)
        assert sale is not None
        return _refund_payment(tx, sale, ret, actor, payload.tender, payload.note).id

    result = journal_service.run_financial_write(
        db, "RETURN_REFUND", key, payload.model_copy(update={"return_id": return_id}),
        record, claims=claims, require_admin=True,
    )
    return PaymentRead.model_validate(db.get(Payment, result))
