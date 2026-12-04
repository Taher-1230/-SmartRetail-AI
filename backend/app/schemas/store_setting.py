import re
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import EmailStr, Field, field_validator, model_validator

from app.schemas.common import CamelModel
from app.utils.image_validation import validate_store_logo

GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
PREFIX_PATTERN = re.compile(r"^[A-Za-z0-9]{2,10}$")


class StoreSettingRead(CamelModel):
    id: uuid.UUID
    setup_completed: bool = False
    setup_mode: Literal["PRODUCTION", "DEMO"] = "PRODUCTION"
    store_name: str
    owner_name: str
    logo_data_url: str | None
    address: str
    city_state_pin: str
    state_name: str = ""
    phone: str
    email: str
    is_gst_registered: bool
    gstin: str | None
    store_state_code: str
    invoice_prefix: str
    currency_code: str
    currency_symbol: str
    tax_pricing_mode: Literal["EXCLUSIVE", "INCLUSIVE"]
    default_tax_rate: Decimal
    default_printer_format: Literal["A4", "80MM", "58MM"]
    default_barcode_size: Literal["40x25", "50x25", "A4"] = "40x25"
    default_reorder_threshold: int
    invoice_footer: str
    return_policy: str
    auto_backup_enabled: bool = True
    backup_retention_count: int = 14
    custom_backup_dir: str | None = None
    last_backup_at: datetime | None = None
    updated_at: datetime


class StoreSettingUpdateRequest(CamelModel):
    store_name: str = Field(min_length=2, max_length=150)
    owner_name: str = Field(default="", max_length=120)
    logo_data_url: str | None = None
    address: str = Field(default="", max_length=300)
    city_state_pin: str = Field(default="", max_length=150)
    state_name: str = Field(default="", max_length=80)
    phone: str = Field(default="", max_length=40)
    email: EmailStr | Literal[""] = ""
    is_gst_registered: bool = False
    gstin: str | None = Field(default=None, max_length=20)
    store_state_code: str = Field(default="", max_length=4)
    invoice_prefix: str = Field(default="JC", min_length=2, max_length=10)
    tax_pricing_mode: Literal["EXCLUSIVE", "INCLUSIVE"] = "EXCLUSIVE"
    default_tax_rate: Decimal = Field(default=Decimal("0.00"), ge=0, le=28, max_digits=5, decimal_places=2)
    default_printer_format: Literal["A4", "80MM", "58MM"] = "80MM"
    default_barcode_size: Literal["40x25", "50x25", "A4"] = "40x25"
    default_reorder_threshold: int = Field(default=5, ge=0, le=1000)
    invoice_footer: str = Field(default="", max_length=300)
    return_policy: str = Field(default="", max_length=500)
    auto_backup_enabled: bool = True
    backup_retention_count: int = Field(default=14, ge=1, le=365)
    custom_backup_dir: str | None = Field(default=None, max_length=500)

    @field_validator("store_name")
    @classmethod
    def clean_store_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Store name must be at least 2 characters.")
        return cleaned

    @field_validator(
        "owner_name",
        "address",
        "city_state_pin",
        "state_name",
        "phone",
        "store_state_code",
        "invoice_footer",
        "return_policy",
    )
    @classmethod
    def strip_optional(cls, value: str) -> str:
        return value.strip()

    @field_validator("invoice_prefix")
    @classmethod
    def validate_prefix(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not PREFIX_PATTERN.match(cleaned):
            raise ValueError("Invoice prefix must be 2-10 alphanumeric characters.")
        return cleaned

    @field_validator("logo_data_url")
    @classmethod
    def validate_logo(cls, value: str | None) -> str | None:
        return validate_store_logo(value)

    @model_validator(mode="after")
    def validate_gst_rules(self) -> "StoreSettingUpdateRequest":
        raw_gstin = (self.gstin or "").strip().upper()
        if self.is_gst_registered:
            if not raw_gstin or not GSTIN_PATTERN.match(raw_gstin):
                raise ValueError(
                    "A valid 15-character GSTIN (e.g. 27AABCU9603R1ZM) is required when GST registration is enabled."
                )
            self.gstin = raw_gstin
            if not self.store_state_code:
                self.store_state_code = raw_gstin[:2]
        else:
            if raw_gstin and not GSTIN_PATTERN.match(raw_gstin):
                raise ValueError("Enter a valid 15-character GSTIN or leave it blank.")
            self.gstin = raw_gstin or None
        return self
