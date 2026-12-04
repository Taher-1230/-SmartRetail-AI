from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.finance import FinancialSettings, JournalEntry, JournalPosting
from app.models.operations import CashSession
from app.models.user import User
from app.schemas.operations import CashMovementInput, CashMovementRead, CashSessionRead, CloseRegister, OpenRegister, RegisterOverview
from app.services.journal_service import Posting, get_financial_settings, post_journal, run_financial_write
from app.services.receivable_service import account_movement
from app.utils.business_time import business_date, utc_now
from app.utils.errors import ApiError
from app.utils.security import TokenClaims

DEPOSITS = {"DEPOSIT", "OWNER_CONTRIBUTION", "CORRECTION_IN"}


def active_session(db: Session) -> CashSession | None:
    return db.scalar(select(CashSession).where(CashSession.open_key == 1))


def authorize_register(actor: User, settings: FinancialSettings) -> None:
    if actor.role != "admin" and not settings.employee_cash_register:
        raise ApiError(403, "Cash register access is restricted.", "FORBIDDEN")


def expected_cash(db: Session, session: CashSession) -> Decimal:
    if session.expected_cash is not None:
        return session.expected_cash
    return session.opening_balance + account_movement(db, "CASH", JournalEntry.cash_session_id == session.id)


def movement_read(entry: JournalEntry, posting: JournalPosting) -> CashMovementRead:
    return CashMovementRead(
        id=entry.id, event_type=entry.event_type, effective_date=entry.effective_date, recorded_at=entry.recorded_at,
        amount=posting.amount, direction="IN" if posting.debit_account == "CASH" else "OUT",
        actor_id=entry.actor_id, note=entry.note, adjusts_session_id=entry.adjusts_session_id,
    )


def cash_session_read(db: Session, session: CashSession, *, include_movements: bool = True) -> CashSessionRead:
    expected = expected_cash(db, session)
    rows = db.execute(
        select(JournalEntry, JournalPosting).join(JournalPosting, JournalPosting.entry_id == JournalEntry.id).where(
            JournalEntry.cash_session_id == session.id,
            (JournalPosting.debit_account == "CASH") | (JournalPosting.credit_account == "CASH"),
        ).order_by(JournalEntry.recorded_at, JournalPosting.position)
    ).all() if include_movements else []
    return CashSessionRead(
        id=session.id, business_date=session.business_date, opened_at=session.opened_at,
        opened_by_id=session.opened_by_id, opened_by_name=db.get(User, session.opened_by_id).name,
        opening_balance=session.opening_balance, expected_cash=expected,
        actual_cash=session.actual_cash, closed_at=session.closed_at, closed_by_id=session.closed_by_id,
        closed_by_name=db.get(User, session.closed_by_id).name if session.closed_by_id else None,
        variance=session.actual_cash - expected if session.actual_cash is not None else None,
        closing_note=session.closing_note, movements=[movement_read(*row) for row in rows],
    )


def overview(db: Session, actor: User, start: date | None, end: date | None) -> RegisterOverview:
    settings = get_financial_settings(db)
    authorize_register(actor, settings)
    current = active_session(db)
    stmt = select(CashSession).where(CashSession.closed_at.is_not(None))
    if start and end and start > end:
        raise ApiError(422, "The start date must be on or before the end date.", "INVALID_DATE_RANGE")
    if start:
        stmt = stmt.where(CashSession.business_date >= start)
    if end:
        stmt = stmt.where(CashSession.business_date <= end)
    history = db.scalars(stmt.order_by(CashSession.closed_at.desc()).limit(200)).all()
    return RegisterOverview(
        enabled=settings.cash_tracking_enabled,
        active=cash_session_read(db, current) if current else None,
        history=[cash_session_read(db, row, include_movements=False) for row in history],
    )


def start_session(db: Session, payload: OpenRegister, key: str, *, claims: TokenClaims) -> CashSessionRead:
    def start(tx: Session, actor: User, settings: FinancialSettings) -> UUID:
        if not settings.cash_tracking_enabled:
            raise ApiError(409, "Enable physical cash tracking in Business settings first.", "CASH_TRACKING_DISABLED")
        if active_session(tx) is not None:
            raise ApiError(409, "A cash register session is already open.", "REGISTER_ALREADY_OPEN")
        now = utc_now()
        current = CashSession(
            id=uuid4(), open_key=1, business_date=business_date(now), opened_at=now,
            opened_by_id=actor.id, opening_balance=payload.opening_balance,
        )
        tx.add(current)
        return current.id

    session_id = run_financial_write(db, "CASH_OPEN", key, payload, start, claims=claims, authorize=authorize_register)
    return cash_session_read(db, db.get(CashSession, session_id))


def close_session(db: Session, payload: CloseRegister, key: str, *, claims: TokenClaims) -> CashSessionRead:
    def close(tx: Session, actor: User, _settings: FinancialSettings) -> UUID:
        current = active_session(tx)
        if current is None or current.id != payload.session_id:
            raise ApiError(409, "The selected register session has already closed or changed.", "REGISTER_NOT_OPEN")
        current.expected_cash = expected_cash(tx, current)
        current.actual_cash = payload.actual_cash
        current.closed_at = utc_now()
        current.closed_by_id = actor.id
        current.closing_note = payload.note
        current.open_key = None
        return current.id

    session_id = run_financial_write(db, "CASH_CLOSE", key, payload, close, claims=claims, authorize=authorize_register)
    return cash_session_read(db, db.get(CashSession, session_id))


def record_movement(db: Session, payload: CashMovementInput, key: str, *, claims: TokenClaims) -> CashMovementRead:
    def record(tx: Session, actor: User, settings: FinancialSettings) -> UUID:
        if not settings.cash_tracking_enabled or active_session(tx) is None:
            raise ApiError(409, "Open a tracked cash session before recording a movement.", "REGISTER_NOT_OPEN")
        correction = payload.kind.startswith("CORRECTION_")
        owner = payload.kind.startswith("OWNER_")
        if (correction or owner) and actor.role != "admin":
            raise ApiError(403, "Only an administrator can record an owner movement or correction.", "FORBIDDEN")
        if correction:
            previous = tx.get(CashSession, payload.adjusts_session_id) if payload.adjusts_session_id else None
            if previous is None or previous.closed_at is None:
                raise ApiError(422, "Select a closed cash session to correct.", "CLOSED_REGISTER_REQUIRED")
        elif payload.adjusts_session_id:
            raise ApiError(422, "Only a correction can reference a closed session.", "INVALID_CASH_MOVEMENT")
        account = "OWNER_EQUITY" if owner else "CASH_TRANSFER"
        incoming = payload.kind in DEPOSITS
        return post_journal(
            tx, source_type="CASH_REGISTER", source_id=uuid4(), event_type=payload.kind,
            actor=actor, postings=[Posting("CASH" if incoming else account, account if incoming else "CASH", payload.amount)],
            adjusts_session_id=payload.adjusts_session_id, note=payload.note,
        )

    entry_id = run_financial_write(db, "CASH_MOVEMENT", key, payload, record, claims=claims, authorize=authorize_register)
    entry = db.get(JournalEntry, entry_id)
    posting = db.scalars(select(JournalPosting).where(JournalPosting.entry_id == entry_id)).one()
    return movement_read(entry, posting)
