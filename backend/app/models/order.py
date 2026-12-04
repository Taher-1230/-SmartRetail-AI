from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import JSON, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils.business_time import utc_now
from app.utils.money import ExactMoney


class RetailOrder(Base):
    __tablename__ = "retail_orders"
    __table_args__ = (
        CheckConstraint("status IN ('DRAFT','CONFIRMED','READY','COMPLETED','CANCELLED')", name="ck_order_status"),
        CheckConstraint("(status = 'COMPLETED') = (completed_sale_id IS NOT NULL)", name="ck_order_completed_invoice"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True, default=uuid4)
    quotation_reference: Mapped[str] = mapped_column(String(40), unique=True)
    order_reference: Mapped[str | None] = mapped_column(String(40), unique=True)
    status: Mapped[str] = mapped_column(String(12), default="DRAFT", index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    customer_id: Mapped[UUID] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), index=True)
    customer_snapshot: Mapped[dict] = mapped_column(JSON)
    totals_snapshot: Mapped[dict] = mapped_column(JSON)
    tax_snapshot: Mapped[dict] = mapped_column(JSON)
    total_amount: Mapped[Decimal] = mapped_column(ExactMoney())
    valid_through: Mapped[date] = mapped_column(Date)
    delivery_date: Mapped[date | None] = mapped_column(Date, index=True)
    event_date: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str] = mapped_column(String(500), default="")
    pricing_approval_reason: Mapped[str | None] = mapped_column(String(500))
    created_by_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    completed_sale_id: Mapped[UUID | None] = mapped_column(ForeignKey("sales.id", ondelete="RESTRICT"), unique=True)

    items = relationship("OrderItem", lazy="selectin", order_by="OrderItem.product_id")


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0 AND unit_price > 0", name="ck_order_item_value"),
    )

    order_id: Mapped[UUID] = mapped_column(ForeignKey("retail_orders.id", ondelete="RESTRICT"), primary_key=True)
    product_id: Mapped[UUID] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), primary_key=True, index=True)
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(ExactMoney())
    product_snapshot: Mapped[dict] = mapped_column(JSON)
    amounts_snapshot: Mapped[dict] = mapped_column(JSON)


class OrderTender(Base):
    __tablename__ = "order_tenders"

    payment_id: Mapped[UUID] = mapped_column(ForeignKey("payments.id", ondelete="RESTRICT"), primary_key=True)
    order_id: Mapped[UUID] = mapped_column(ForeignKey("retail_orders.id", ondelete="RESTRICT"), index=True)


class OrderEvent(Base):
    __tablename__ = "order_events"

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(ForeignKey("retail_orders.id", ondelete="RESTRICT"), index=True)
    event: Mapped[str] = mapped_column(String(30))
    note: Mapped[str] = mapped_column(String(500), default="")
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
