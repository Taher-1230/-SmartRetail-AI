from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.finance import FinancialSettings, LegacyReconciliation, Payment, PaymentAllocation
from app.models.purchase import Purchase
from app.models.user import User
from app.schemas.finance import PaymentRead, TenderInput
from app.schemas.purchase import PurchaseSettlement, SupplierPaymentRequest
from app.services import journal_service
from app.services.journal_service import Allocation, Posting
from app.services.receivable_service import allocated_amount
from app.utils.errors import ApiError
from app.utils.money import q2
from app.utils.security import TokenClaims

ZERO = Decimal("0.00")


def purchase_settlement(db: Session, purchase: Purchase) -> PurchaseSettlement:
    if purchase.status == "DRAFT":
        return PurchaseSettlement(status="DRAFT", due_date=purchase.payment_due_date)

    historical = None
    if purchase.finance_recorded:
        payable = purchase.total_amount
    else:
        prior = db.scalar(select(LegacyReconciliation).where(
            LegacyReconciliation.purchase_id == purchase.id,
        ).order_by(LegacyReconciliation.revision.desc()).limit(1))
        if prior is None or prior.status == "REVERSED":
            return PurchaseSettlement(status="UNKNOWN")
        payable = prior.outstanding
        historical = prior.status

    paid = allocated_amount(db, PaymentAllocation.purchase_id == purchase.id)
    outstanding = payable - paid
    status = "PAID" if outstanding == ZERO else ("PARTIAL" if paid > ZERO or historical == "PARTIAL" else "UNPAID")
    return PurchaseSettlement(
        status=status, paid=paid, outstanding=outstanding,
        due_date=purchase.payment_due_date, historical_status=historical,
    )


def post_purchase(
    db: Session, purchase: Purchase, actor: User, tenders: list[TenderInput], asset_change: Decimal,
) -> None:
    if sum((item.amount for item in tenders), ZERO) > purchase.total_amount:
        raise ApiError(409, "Initial payments exceed the purchase total.", "OVERPAYMENT")
    if len({item.method for item in tenders}) != len(tenders):
        raise ApiError(422, "Enter each payment method once.", "DUPLICATE_TENDER")
    lines = [Posting("INVENTORY", "PAYABLE", purchase.subtotal)]
    if purchase.tax_amount > ZERO:
        lines.append(Posting("PURCHASE_TAX", "PAYABLE", purchase.tax_amount))
    difference = q2(asset_change) - purchase.subtotal
    if difference > ZERO:
        lines.append(Posting("INVENTORY", "COST_ROUNDING", difference))
    elif difference < ZERO:
        lines.append(Posting("COST_ROUNDING", "INVENTORY", -difference))
    journal_service.post_journal(
        db, source_type="PURCHASE", source_id=purchase.id, event_type="PURCHASE_CONFIRMED",
        actor=actor, effective_date=purchase.purchase_date, supplier_id=purchase.supplier_id, postings=lines,
    )
    for item in tenders:
        _supplier_payment(db, actor, item, purchase.supplier_id, [Allocation(item.amount, purchase_id=purchase.id)], "")


def _supplier_payment(
    db: Session, actor: User, tender: TenderInput, supplier_id: UUID, allocations: list[Allocation], note: str,
) -> Payment:
    if tender.cash_tendered is not None:
        raise ApiError(422, "Enter the exact payment amount paid to the supplier.", "INVALID_SUPPLIER_TENDER")
    return journal_service.record_payment(
        db, actor=actor, tender=tender, direction="OUT", purpose="SUPPLIER_PAYMENT",
        contra_account="PAYABLE", supplier_id=supplier_id, allocations=allocations, note=note,
    )


def record_supplier_payment(
    db: Session, supplier_id: UUID, payload: SupplierPaymentRequest, key: str, *, claims: TokenClaims,
) -> PaymentRead:
    def record(tx: Session, actor: User, _settings: FinancialSettings) -> UUID:
        allocations = []
        for item in sorted(payload.allocations, key=lambda row: row.purchase_id):
            purchase = tx.get(Purchase, item.purchase_id, with_for_update=True, populate_existing=True)
            if purchase is None or purchase.supplier_id != supplier_id:
                raise ApiError(404, "Purchase not found for this supplier.", "PURCHASE_NOT_FOUND")
            settlement = purchase_settlement(tx, purchase)
            if settlement.outstanding is None:
                raise ApiError(409, "Verify the supplier's historical balance or confirm the purchase first.", "PAYABLE_UNKNOWN")
            if item.amount > settlement.outstanding:
                raise ApiError(409, "Payment exceeds the balance of a purchase.", "OVERPAYMENT")
            allocations.append(Allocation(item.amount, purchase_id=purchase.id))
        return _supplier_payment(tx, actor, payload.tender, supplier_id, allocations, payload.note).id

    result = journal_service.run_financial_write(
        db, "SUPPLIER_PAYMENT", key, payload.model_copy(update={"supplier_id": supplier_id}),
        record, claims=claims, require_admin=True,
    )
    return PaymentRead.model_validate(db.get(Payment, result))
