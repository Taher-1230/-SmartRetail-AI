from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.finance import FinancialSettings, JournalEntry, LegacyReconciliation, PaymentAllocation
from app.models.purchase import Purchase
from app.models.user import User
from app.schemas.finance import LegacyReconciliationRead, LegacyReconciliationWrite
from app.services.customer_service import get_customer
from app.services.journal_service import Posting, post_journal, reverse_journal, run_financial_write
from app.utils.business_time import business_date
from app.utils.errors import ApiError
from app.utils.security import TokenClaims

SOURCE = "LEGACY_RECONCILIATION"
OPENING = "OPENING_BALANCE"


def _target_key(customer_id: UUID | None, purchase_id: UUID | None) -> str:
    if (customer_id is None) == (purchase_id is None):
        raise ApiError(422, "Select one customer or one historical purchase.", "RECONCILIATION_TARGET")
    return f"customer:{customer_id}" if customer_id else f"purchase:{purchase_id}"


def _history_query(key: str):
    return select(LegacyReconciliation).where(
        LegacyReconciliation.target_key == key,
    ).order_by(LegacyReconciliation.revision.desc())


def history(db: Session, customer_id: UUID | None, purchase_id: UUID | None) -> list[LegacyReconciliationRead]:
    rows = db.scalars(_history_query(_target_key(customer_id, purchase_id)))
    return [LegacyReconciliationRead.model_validate(row) for row in rows]


def _historical_purchase(db: Session, purchase_id: UUID) -> Purchase:
    purchase = db.get(Purchase, purchase_id, with_for_update=True, populate_existing=True)
    if purchase is None:
        raise ApiError(404, "Purchase not found.", "PURCHASE_NOT_FOUND")
    posted = db.scalar(select(JournalEntry.id).where(
        JournalEntry.source_type == "PURCHASE", JournalEntry.source_id == purchase.id,
    ).limit(1))
    if purchase.status != "CONFIRMED" or purchase.finance_recorded or posted is not None:
        raise ApiError(409, "Only confirmed historical purchases can be reconciled.", "NOT_LEGACY_PURCHASE")
    return purchase


def record_reconciliation(
    db: Session, payload: LegacyReconciliationWrite, request_key: str, *, claims: TokenClaims,
) -> LegacyReconciliationRead:
    def record(tx: Session, actor: User, _settings: FinancialSettings) -> UUID:
        key = _target_key(payload.customer_id, payload.purchase_id)
        previous = tx.scalar(_history_query(key).limit(1))
        if payload.effective_date > business_date() or (previous and payload.effective_date < previous.effective_date):
            raise ApiError(422, "Enter an effective date from the previous reconciliation date through today.", "RECONCILIATION_DATE")
        if payload.status == "REVERSED" and (previous is None or previous.status == "REVERSED"):
            raise ApiError(409, "There is no active reconciliation to reverse.", "RECONCILIATION_STATE")

        supplier_id = None
        if payload.customer_id:
            get_customer(tx, payload.customer_id)
            if payload.status not in ("OPENING", "REVERSED"):
                raise ApiError(422, "Select opening balance or reversal for a customer.", "RECONCILIATION_STATUS")
        else:
            assert payload.purchase_id is not None
            purchase = _historical_purchase(tx, payload.purchase_id)
            supplier_id = purchase.supplier_id
            if payload.effective_date < purchase.purchase_date:
                raise ApiError(422, "The effective date cannot precede the purchase.", "RECONCILIATION_DATE")
            valid_amount = {
                "UNPAID": payload.outstanding == purchase.total_amount,
                "PARTIAL": Decimal(0) < payload.outstanding < purchase.total_amount,
                "PAID": payload.outstanding == 0,
                "REVERSED": payload.outstanding == 0,
            }
            if not valid_amount.get(payload.status):
                raise ApiError(422, "The verified outstanding amount does not match the settlement status.", "RECONCILIATION_AMOUNT")

        if previous is not None:
            allocation_match = PaymentAllocation.reconciliation_id == previous.id
            if payload.purchase_id:
                allocation_match = or_(allocation_match, PaymentAllocation.purchase_id == payload.purchase_id)
            if tx.scalar(select(PaymentAllocation.id).where(allocation_match).limit(1)):
                raise ApiError(409, "This balance already has allocated payments.", "RECONCILIATION_ALLOCATED")

        record_id = uuid4()
        tx.add(LegacyReconciliation(
            **payload.model_dump(), id=record_id, target_key=key, recorded_by_id=actor.id,
            revision=previous.revision + 1 if previous else 1, supersedes_id=previous.id if previous else None,
        ))
        tx.flush()
        if previous is not None:
            original = tx.scalar(select(JournalEntry).where(
                JournalEntry.source_type == SOURCE, JournalEntry.source_id == previous.id, JournalEntry.event_type == OPENING,
            ))
            if original is not None:
                reverse_journal(
                    tx, original, actor=actor, source_id=record_id, event_type="OPENING_BALANCE_REVERSAL",
                    effective_date=payload.effective_date, note=payload.reason,
                )
        if payload.outstanding > 0:
            debit, credit = ("RECEIVABLE", OPENING) if payload.customer_id else (OPENING, "PAYABLE")
            post_journal(
                tx, source_type=SOURCE, source_id=record_id, event_type=OPENING, actor=actor,
                effective_date=payload.effective_date, customer_id=payload.customer_id, supplier_id=supplier_id,
                note=payload.reason, postings=[Posting(debit, credit, payload.outstanding)],
            )
        return record_id

    result_id = run_financial_write(db, "LEGACY_RECONCILIATION", request_key, payload, record, claims=claims, require_admin=True)
    result = db.get(LegacyReconciliation, result_id)
    assert result is not None
    return LegacyReconciliationRead.model_validate(result)
