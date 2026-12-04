from decimal import Decimal
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.utils.money import ExactMoney


class ProductPriceTier(Base):
    __tablename__ = "product_price_tiers"
    __table_args__ = (
        CheckConstraint("minimum_quantity > 0 AND unit_price > 0 AND CAST(unit_price AS TEXT) <> 'NaN'", name="ck_price_tier_amount"),
    )

    product_id: Mapped[UUID] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), primary_key=True)
    minimum_quantity: Mapped[int] = mapped_column(Integer, primary_key=True)
    unit_price: Mapped[Decimal] = mapped_column(ExactMoney())
