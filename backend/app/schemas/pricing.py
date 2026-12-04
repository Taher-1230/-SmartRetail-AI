from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from app.schemas.common import CamelModel
from app.schemas.finance import PositiveAmount

PriceSource = Literal["RETAIL", "WHOLESALE", "TIER", "OVERRIDE", "AGREED"]


class PriceTier(CamelModel):
    minimum_quantity: int = Field(ge=1, le=1_000_000)
    unit_price: PositiveAmount


class ProductPricing(CamelModel):
    mrp: PositiveAmount | None = None
    wholesale_price: PositiveAmount | None = None
    wholesale_min_quantity: int = Field(default=1, ge=1, le=1_000_000)
    tiers: list[PriceTier] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def check_tiers(self) -> "ProductPricing":
        if len({tier.minimum_quantity for tier in self.tiers}) != len(self.tiers):
            raise ValueError("Enter each quantity threshold once.")
        prices = [tier.unit_price for tier in self.tiers]
        if self.wholesale_price:
            prices.append(self.wholesale_price)
        if self.mrp and any(price > self.mrp for price in prices):
            raise ValueError("Wholesale prices and quantity tiers must be at or below MRP.")
        return self


class PricedLine(CamelModel):
    product_id: UUID
    unit_price: Decimal
    source: PriceSource


class PricingPreview(CamelModel):
    lines: list[PricedLine]
    subtotal: Decimal
    discount_total: Decimal
    tax_amount: Decimal
    taxable_amount: Decimal
    total_amount: Decimal
    cgst_amount: Decimal
    sgst_amount: Decimal
    igst_amount: Decimal
    below_cost: bool
