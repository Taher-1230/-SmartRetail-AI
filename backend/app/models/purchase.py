import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, Uuid, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils.money import ExactMoney, ExactRate


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Purchase(Base):
    __tablename__ = "purchases"
    __table_args__ = (
        Index("ix_purchases_due_supplier", "payment_due_date", "supplier_id"),
        CheckConstraint("status IN ('DRAFT', 'CONFIRMED')", name="ck_purchases_status"),
        CheckConstraint("subtotal >= 0", name="ck_purchases_subtotal_non_negative"),
        CheckConstraint("tax_amount >= 0", name="ck_purchases_tax_non_negative"),
        CheckConstraint("total_amount >= 0", name="ck_purchases_total_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    purchase_ref: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    supplier_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("suppliers.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    supplier_invoice_number: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    purchase_date: Mapped[date] = mapped_column(Date, nullable=False)
    finance_recorded: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    payment_due_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="DRAFT", index=True)
    subtotal: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(
        ExactMoney(), nullable=False, default=Decimal("0.00")
    )
    total_amount: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)
    notes: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    confirmed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    supplier = relationship("Supplier", back_populates="purchases")
    created_by = relationship("User", foreign_keys=[created_by_id])
    confirmed_by = relationship("User", foreign_keys=[confirmed_by_id])
    items = relationship("PurchaseItem", back_populates="purchase", cascade="all, delete-orphan")


class PurchaseItem(Base):
    __tablename__ = "purchase_items"
    __table_args__ = (
        CheckConstraint("quantity_received > 0", name="ck_purchase_items_qty_positive"),
        CheckConstraint("unit_purchase_cost > 0", name="ck_purchase_items_cost_positive"),
        CheckConstraint("tax_rate >= 0", name="ck_purchase_items_tax_rate_non_negative"),
        CheckConstraint("tax_amount >= 0", name="ck_purchase_items_tax_non_negative"),
        CheckConstraint("line_total >= 0", name="ck_purchase_items_total_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    purchase_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("purchases.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    quantity_received: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_purchase_cost: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)
    tax_rate: Mapped[Decimal] = mapped_column(
        ExactRate(), nullable=False, default=Decimal("0.00")
    )
    tax_amount: Mapped[Decimal] = mapped_column(
        ExactMoney(), nullable=False, default=Decimal("0.00")
    )
    line_total: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)

    purchase = relationship("Purchase", back_populates="items")
    product = relationship("Product")
