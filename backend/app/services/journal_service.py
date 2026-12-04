"""Shared transaction and journal boundaries for business operations."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import hashlib
from uuid import UUID, uuid4

from pydantic import BaseModel
from sqlalchemy import insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import run_in_write_transaction
from app.dependencies.auth import revalidate_actor
from app.models.finance import FinancialRequest, FinancialSettings, JournalEntry, JournalPosting, Payment, PaymentAllocation
from app.models.operations import CashSession
from app.models.user import User
from app.schemas.finance import TenderInput
from app.services.counter_service import next_dated_document_ref
from app.utils.business_time import BUSINESS_ZONE, business_date, utc_now
from app.utils.errors import ApiError
from app.utils.money import q2
from app.utils.security import TokenClaims

TENDER_ACCOUNTS = {"Cash": "CASH", "UPI": "UPI", "Card": "CARD", "BankTransfer": "BANK"}


@dataclass(frozen=True)
class Posting:
    debit: str
    credit: str
    amount: Decimal


@dataclass(frozen=True)
class Allocation:
    amount: Decimal
    sale_id: UUID | None = None
    purchase_id: UUID | None = None
    return_id: UUID | None = None
    reconciliation_id: UUID | None = None


def get_financial_settings(db: Session, *, lock: bool = False) -> FinancialSettings:
    stmt = select(FinancialSettings).where(FinancialSettings.id == 1)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    row = db.scalar(stmt)
    if row is not None:
        return row
    if not lock:
        return FinancialSettings(
            id=1, default_credit_policy="DISABLED", warn_duplicate_phone=True,
            employee_credit_sales=False, employee_collections=False, cash_tracking_enabled=False,
            employee_cash_register=False, employee_expenses=False, employee_discount_limit_percent=Decimal('50.00'),
        )
    insert_settings = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    db.execute(insert_settings(FinancialSettings).values(id=1).on_conflict_do_nothing(index_elements=["id"]))
    return db.scalars(stmt).one()


def run_financial_write(
    db: Session,
    operation: str,
    request_key: str | None,
    payload: BaseModel,
    perform: Callable[[Session, User, FinancialSettings], UUID],
    *,
    claims: TokenClaims | None = None,
    actor: User | None = None,
    require_admin: bool = False,
    authorize: Callable[[User, FinancialSettings], None] | None = None,
) -> UUID:
    """Serialize financial writes before taking any document and stock locks."""
    environment = get_settings().active_env

    def action(tx: Session) -> UUID:
        settings = get_financial_settings(tx, lock=True)
        user = revalidate_actor(tx, claims=claims, actor=actor, require_admin=require_admin)
        if authorize is not None:
            authorize(user, settings)
        if request_key is None:
            return perform(tx, user, settings)
        if not 1 <= len(request_key) <= 128 or not request_key.isascii() or not request_key.isprintable():
            raise ApiError(422, "Enter a valid idempotency key.", "INVALID_IDEMPOTENCY_KEY")
        body = payload.model_dump_json(exclude={"idempotency_key"})
        digest = hashlib.sha256(f"{user.id}:{body}".encode("utf-8")).hexdigest()
        previous = tx.scalar(select(FinancialRequest).where(
            FinancialRequest.environment == environment,
            FinancialRequest.operation == operation,
            FinancialRequest.request_key == request_key,
        ))
        if previous:
            if previous.digest != digest:
                raise ApiError(409, "This request key was already used with different details.", "IDEMPOTENCY_CONFLICT")
            return previous.result_id

        result_id = perform(tx, user, settings)
        tx.add(FinancialRequest(
            environment=environment, operation=operation, request_key=request_key,
            digest=digest, result_id=result_id,
        ))
        return result_id

    return run_in_write_transaction(db, action)


def post_journal(
    db: Session,
    *,
    source_type: str,
    source_id: UUID,
    event_type: str,
    actor: User,
    postings: Iterable[Posting],
    effective_date: date | None = None,
    customer_id: UUID | None = None,
    supplier_id: UUID | None = None,
    reverses_id: UUID | None = None,
    note: str = "",
    is_demo: bool = False,
    adjusts_session_id: UUID | None = None,
) -> UUID:
    """Insert complete paired postings before sealing their immutable header."""
    lines = list(postings)
    if not lines or any(line.amount <= 0 or q2(line.amount) != line.amount for line in lines):
        raise ValueError("Journal postings require positive whole-paise amounts.")
    demo_mode = get_settings().active_env == "demo"
    demo_record = is_demo or actor.is_demo or demo_mode
    cash_session_id = None
    if (demo_mode or not demo_record) and any("CASH" in (line.debit, line.credit) for line in lines):
        if get_financial_settings(db).cash_tracking_enabled:
            cash_session_id = db.scalar(select(CashSession.id).where(CashSession.open_key == 1))
            if cash_session_id is None:
                raise ApiError(409, "Open the cash register before recording a cash transaction.", "REGISTER_NOT_OPEN")
    entry_id = uuid4()
    db.execute(insert(JournalPosting.__table__), [
        {"entry_id": entry_id, "position": position, "debit_account": line.debit,
         "credit_account": line.credit, "amount": line.amount}
        for position, line in enumerate(lines, start=1)
    ])
    db.execute(insert(JournalEntry.__table__).values(
        id=entry_id, source_type=source_type, source_id=source_id, event_type=event_type,
        effective_date=effective_date or business_date(), actor_id=actor.id, customer_id=customer_id,
        supplier_id=supplier_id, reverses_id=reverses_id, note=note,
        is_demo=demo_record, cash_session_id=cash_session_id, adjusts_session_id=adjusts_session_id,
    ))
    return entry_id


def reverse_journal(
    db: Session, original: JournalEntry, *, actor: User, source_id: UUID,
    event_type: str, effective_date: date, note: str,
) -> UUID:
    lines = db.scalars(select(JournalPosting).where(
        JournalPosting.entry_id == original.id,
    ).order_by(JournalPosting.position)).all()
    return post_journal(
        db, source_type=original.source_type, source_id=source_id, event_type=event_type,
        actor=actor, effective_date=effective_date, reverses_id=original.id, note=note,
        is_demo=original.is_demo, customer_id=original.customer_id, supplier_id=original.supplier_id,
        postings=[Posting(line.credit_account, line.debit_account, line.amount) for line in lines],
    )


def record_payment(
    db: Session,
    *,
    actor: User,
    tender: TenderInput,
    direction: str,
    purpose: str,
    contra_account: str,
    allocations: Iterable[Allocation] = (),
    customer_id: UUID | None = None,
    supplier_id: UUID | None = None,
    note: str = "",
    is_demo: bool = False,
) -> Payment:
    lines = list(allocations)
    if lines and sum((line.amount for line in lines), Decimal("0.00")) != tender.amount:
        raise ValueError("Payment allocations must equal the amount being recorded.")
    if direction not in ("IN", "OUT"):
        raise ValueError("Invalid payment direction.")

    payment_id = uuid4()
    account = TENDER_ACCOUNTS[tender.method]
    debit, credit = (account, contra_account) if direction == "IN" else (contra_account, account)
    journal_id = post_journal(
        db, source_type="PAYMENT", source_id=payment_id, event_type=purpose, actor=actor,
        postings=[Posting(debit, credit, tender.amount)], customer_id=customer_id,
        supplier_id=supplier_id, note=note, is_demo=is_demo,
    )

    reference = next_dated_document_ref(
        db, prefix="RCPT" if direction == "IN" else "PMT",
        model_cls=Payment, column_attr=Payment.reference, now=utc_now().astimezone(BUSINESS_ZONE),
    )
    payment = Payment(
        id=payment_id, reference=reference, method=tender.method, direction=direction,
        purpose=purpose, amount=tender.amount, cash_tendered=tender.cash_tendered,
        change_returned=q2(tender.cash_tendered - tender.amount) if tender.cash_tendered is not None else None,
        customer_id=customer_id, supplier_id=supplier_id, recorded_by_id=actor.id,
        journal_entry_id=journal_id, note=note,
    )
    db.add(payment)
    db.flush()
    db.add_all([
        PaymentAllocation(payment_id=payment_id, sale_id=line.sale_id, purchase_id=line.purchase_id,
                          return_id=line.return_id, reconciliation_id=line.reconciliation_id, amount=line.amount)
        for line in lines
    ])
    db.flush()
    return payment
