"""Concurrency-safe sequential document numbering & internal barcode allocation."""
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models.document_counter import DocumentCounter
from app.models.product import Product
from app.models.sale import Sale


def _next_counter_value(db: Session, counter_key: str, initial_seed: int = 0) -> int:
    """Atomically increment and lock a named sequence counter across PostgreSQL and SQLite.

    Must execute inside an active transaction:
    - PostgreSQL: UPSERT + SELECT ... FOR UPDATE with populate_existing=True.
    - SQLite: runs inside BEGIN IMMEDIATE write transaction, guaranteeing exclusive writer lock.
    """
    dialect = db.get_bind().dialect.name
    now = datetime.now(timezone.utc)
    if dialect == "postgresql":
        stmt = (
            pg_insert(DocumentCounter)
            .values(counter_key=counter_key, last_value=initial_seed, updated_at=now)
            .on_conflict_do_nothing(index_elements=["counter_key"])
        )
        db.execute(stmt)
        lock_stmt = (
            select(DocumentCounter)
            .where(DocumentCounter.counter_key == counter_key)
            .execution_options(populate_existing=True)
            .with_for_update()
        )
        row = db.scalar(lock_stmt)
        assert row is not None
    else:
        row = db.get(DocumentCounter, counter_key, populate_existing=True)
        if row is None:
            row = DocumentCounter(
                counter_key=counter_key,
                last_value=initial_seed,
                updated_at=now,
            )
            db.add(row)
            db.flush()

    if row.last_value < initial_seed:
        row.last_value = initial_seed
    row.last_value += 1
    row.updated_at = now
    db.flush()
    return row.last_value


def _max_existing_invoice_seq(db: Session, prefix: str) -> int:
    existing = db.scalars(select(Sale.invoice_number).where(Sale.invoice_number.like(f"{prefix}%"))).all()
    max_seq = 0
    for inv in existing:
        tail = inv[len(prefix) :]
        if tail.isdigit():
            max_seq = max(max_seq, int(tail))
    return max_seq


def next_invoice_number(db: Session, store_prefix: str, now: datetime) -> str:
    """Generate a guaranteed-unique sequential invoice number under concurrent checkouts."""
    cleaned_prefix = "".join(ch for ch in store_prefix.upper() if ch.isalnum()) or "JC"
    date_part = now.strftime("%Y%m%d")
    full_prefix = f"{cleaned_prefix}-{date_part}-"
    counter_key = f"INVOICE:{full_prefix}"

    seed_floor = _max_existing_invoice_seq(db, full_prefix)
    seq = _next_counter_value(db, counter_key, initial_seed=seed_floor)
    candidate = f"{full_prefix}{seq:04d}"
    while db.scalar(select(Sale.id).where(Sale.invoice_number == candidate)) is not None:
        seq = _next_counter_value(db, counter_key, initial_seed=seq)
        candidate = f"{full_prefix}{seq:04d}"
    return candidate


def next_internal_barcode(db: Session, store_prefix: str = "JC") -> str:
    """Allocate a unique non-GS1 alphanumeric Code 128 internal barcode (e.g. JC-100001)."""
    cleaned_prefix = "".join(ch for ch in store_prefix.upper() if ch.isalnum())[:4] or "JC"
    counter_key = f"BARCODE:{cleaned_prefix}"

    existing = db.scalars(
        select(Product.barcode).where(func.upper(Product.barcode).like(f"{cleaned_prefix}-%"))
    ).all()
    seed_floor = 100000
    for code in existing:
        parts = code.split("-", 1)
        if len(parts) == 2 and parts[1].isdigit():
            seed_floor = max(seed_floor, int(parts[1]))

    seq = _next_counter_value(db, counter_key, initial_seed=seed_floor)
    candidate = f"{cleaned_prefix}-{seq}"
    while db.scalar(select(Product.id).where(func.upper(Product.barcode) == candidate)) is not None:
        seq = _next_counter_value(db, counter_key, initial_seed=seq)
        candidate = f"{cleaned_prefix}-{seq}"
    return candidate


def next_dated_document_ref(
    db: Session,
    *,
    prefix: str,
    model_cls: type,
    column_attr,
    now: datetime,
) -> str:
    """Generate sequential daily references such as PUR-YYYYMMDD-NNNN or RET-YYYYMMDD-NNNN."""
    date_part = now.strftime("%Y%m%d")
    full_prefix = f"{prefix}-{date_part}-"
    counter_key = f"DOC:{full_prefix}"

    existing = db.scalars(select(column_attr).where(column_attr.like(f"{full_prefix}%"))).all()
    seed_floor = 0
    for ref in existing:
        tail = str(ref)[len(full_prefix) :]
        if tail.isdigit():
            seed_floor = max(seed_floor, int(tail))

    seq = _next_counter_value(db, counter_key, initial_seed=seed_floor)
    candidate = f"{full_prefix}{seq:04d}"
    while db.scalar(select(model_cls.id).where(column_attr == candidate)) is not None:  # type: ignore[attr-defined]
        seq = _next_counter_value(db, counter_key, initial_seed=seq)
        candidate = f"{full_prefix}{seq:04d}"
    return candidate
