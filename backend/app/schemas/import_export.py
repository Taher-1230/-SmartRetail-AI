from decimal import Decimal
from typing import Literal

from pydantic import Field

from app.schemas.common import CamelModel, Money


class ImportRowPreview(CamelModel):
    row_number: int
    sku: str
    name: str
    barcode: str
    barcode_source: Literal["INTERNAL", "MANUFACTURER"]
    category: str
    brand: str
    colour: str
    size: str
    hsn_code: str | None = None
    tax_rate: Decimal = Decimal("0.00")
    purchase_price: Money
    selling_price: Money
    stock_quantity: int
    reorder_threshold: int
    valid: bool
    errors: list[str]


class ImportPreviewResponse(CamelModel):
    total_rows: int
    valid_count: int
    invalid_count: int
    rows: list[ImportRowPreview]


class ImportConfirmRowInput(CamelModel):
    sku: str
    name: str
    barcode: str
    barcode_source: Literal["INTERNAL", "MANUFACTURER"] = "MANUFACTURER"
    category: str
    brand: str
    colour: str
    size: str
    hsn_code: str | None = None
    tax_rate: Decimal = Decimal("0.00")
    purchase_price: Decimal
    selling_price: Decimal
    stock_quantity: int
    reorder_threshold: int


class ImportConfirmRequest(CamelModel):
    rows: list[ImportConfirmRowInput] = Field(min_length=1, max_length=2000)


class ImportConfirmResponse(CamelModel):
    created_count: int
    message: str
