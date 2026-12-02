import re
import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import Field, field_validator, model_validator

from app.schemas.common import CamelModel, Money

SKU_PATTERN = re.compile(r"^[A-Za-z0-9-]{3,64}$")
BARCODE_PATTERN = re.compile(r"^[0-9]{6,64}$")


class ProductCreateRequest(CamelModel):
    name: str = Field(min_length=2, max_length=200)
    sku: str = Field(min_length=3, max_length=64)
    barcode: str = Field(min_length=6, max_length=64)
    category_id: uuid.UUID
    brand: str = Field(min_length=1, max_length=120)
    colour: str = Field(min_length=1, max_length=80)
    size: str = Field(min_length=1, max_length=80)
    purchase_price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    selling_price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    stock_quantity: int = Field(ge=0)
    reorder_threshold: int = Field(ge=0)

    @field_validator("name", "brand", "colour", "size")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned

    @field_validator("sku")
    @classmethod
    def validate_sku(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not SKU_PATTERN.match(cleaned):
            raise ValueError("SKU must be 3–64 characters (letters, numbers, hyphens).")
        return cleaned

    @field_validator("barcode")
    @classmethod
    def validate_barcode(cls, value: str) -> str:
        cleaned = value.strip()
        if not BARCODE_PATTERN.match(cleaned):
            raise ValueError("Barcode must contain 6–64 numeric digits.")
        return cleaned

    @model_validator(mode="after")
    def validate_pricing(self) -> "ProductCreateRequest":
        if self.selling_price < self.purchase_price:
            raise ValueError("Selling price must be at least equal to purchase price.")
        return self


class ProductUpdateRequest(CamelModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    sku: str | None = Field(default=None, min_length=3, max_length=64)
    barcode: str | None = Field(default=None, min_length=6, max_length=64)
    category_id: uuid.UUID | None = None
    brand: str | None = Field(default=None, min_length=1, max_length=120)
    colour: str | None = Field(default=None, min_length=1, max_length=80)
    size: str | None = Field(default=None, min_length=1, max_length=80)
    purchase_price: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    selling_price: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    reorder_threshold: int | None = Field(default=None, ge=0)
    is_active: bool | None = None

    @field_validator("sku")
    @classmethod
    def validate_optional_sku(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        if not SKU_PATTERN.match(cleaned):
            raise ValueError("SKU must be 3–64 characters (letters, numbers, hyphens).")
        return cleaned

    @field_validator("barcode")
    @classmethod
    def validate_optional_barcode(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not BARCODE_PATTERN.match(cleaned):
            raise ValueError("Barcode must contain 6–64 numeric digits.")
        return cleaned


class ProductRead(CamelModel):
    id: uuid.UUID
    name: str
    sku: str
    barcode: str
    category_id: uuid.UUID
    category: str
    brand: str
    colour: str
    size: str
    purchase_price: Money
    selling_price: Money
    stock_quantity: int
    reorder_threshold: int
    is_active: bool
    is_demo: bool
    created_at: datetime
    updated_at: datetime


class ProductListResponse(CamelModel):
    items: list[ProductRead]
    total: int
