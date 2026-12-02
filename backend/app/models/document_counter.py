from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DocumentCounter(Base):
    """Row-locked atomic sequence counter for concurrent invoices, barcodes, POs, and returns."""

    __tablename__ = "document_counters"
    __table_args__ = (
        CheckConstraint("last_value >= 0", name="ck_document_counters_non_negative"),
    )

    counter_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    last_value: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
