import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils.money import ExactMoney, ExactRate, ExactWacCost


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("purchase_price > 0", name="ck_products_purchase_price_positive"),
        CheckConstraint(
            "purchase_price_exact IS NULL OR purchase_price_exact > 0",
            name="ck_products_purchase_exact_positive",
        ),
        CheckConstraint("selling_price >= purchase_price", name="ck_products_selling_gte_purchase"),
        CheckConstraint("stock_quantity >= 0", name="ck_products_stock_non_negative"),
        CheckConstraint("reorder_threshold >= 0", name="ck_products_threshold_non_negative"),
        CheckConstraint(
            "barcode_source IN ('INTERNAL', 'MANUFACTURER')",
            name="ck_products_barcode_source",
        ),
        CheckConstraint("tax_rate >= 0", name="ck_products_tax_rate_non_negative"),
        CheckConstraint(
            "tax_mode_override IS NULL OR tax_mode_override IN ('EXCLUSIVE', 'INCLUSIVE')",
            name="ck_products_tax_mode_override",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    sku: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    barcode: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    barcode_source: Mapped[str] = mapped_column(String(16), nullable=False, default="INTERNAL")
    category_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("categories.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    brand: Mapped[str] = mapped_column(String(120), nullable=False)
    colour: Mapped[str] = mapped_column(String(80), nullable=False)
    size: Mapped[str] = mapped_column(String(80), nullable=False)
    hsn_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    tax_rate: Mapped[Decimal] = mapped_column(ExactRate(), nullable=False, default=Decimal("0.00"))
    tax_mode_override: Mapped[str | None] = mapped_column(String(16), nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    purchase_price: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)
    purchase_price_exact: Mapped[Decimal | None] = mapped_column(ExactWacCost(), nullable=True)
    mrp: Mapped[Decimal | None] = mapped_column(ExactMoney())
    wholesale_price: Mapped[Decimal | None] = mapped_column(ExactMoney())
    wholesale_min_quantity: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    selling_price: Mapped[Decimal] = mapped_column(ExactMoney(), nullable=False)
    stock_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reorder_threshold: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    category = relationship("Category", back_populates="products")
    sale_items = relationship("SaleItem", back_populates="product")
    stock_movements = relationship("StockMovement", back_populates="product")
