import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator

from app.schemas.common import CamelModel, Money
from app.schemas.product import ProductRead


class InventorySummaryRead(CamelModel):
    total_units: int
    cost_value: Money | None = None
    retail_value: Money
    low_stock_count: int
    out_of_stock_count: int
    healthy_stock_count: int


class InventoryOverviewResponse(CamelModel):
    summary: InventorySummaryRead
    items: list[ProductRead]


class InventoryAdjustRequest(CamelModel):
    product_id: uuid.UUID
    quantity_change: int
    reason: str = Field(min_length=2, max_length=255)
    movement_type: Literal["RESTOCK", "ADJUSTMENT"] | None = None

    @field_validator("quantity_change")
    @classmethod
    def validate_non_zero(cls, value: int) -> int:
        if value == 0:
            raise ValueError("Quantity change must be a non-zero integer.")
        return value

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Please provide a valid adjustment reason.")
        return cleaned


class StockMovementRead(CamelModel):
    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    sku: str
    actor_id: uuid.UUID
    adjusted_by: str
    sale_id: uuid.UUID | None
    purchase_id: uuid.UUID | None = None
    return_id: uuid.UUID | None = None
    movement_type: str
    previous_quantity: int
    quantity_change: int
    new_quantity: int
    unit_cost_snapshot: Money | None = None
    reason: str
    is_demo: bool
    created_at: datetime


class InventoryAdjustResponse(CamelModel):
    adjustment: StockMovementRead
    product: ProductRead
