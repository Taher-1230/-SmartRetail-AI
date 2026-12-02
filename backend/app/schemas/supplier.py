import re
import uuid
from datetime import datetime

from pydantic import EmailStr, Field, field_validator

from app.schemas.common import CamelModel

GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


class SupplierCreateRequest(CamelModel):
    name: str = Field(min_length=2, max_length=150)
    contact_person: str = Field(default="", max_length=120)
    phone: str = Field(default="", max_length=40)
    email: EmailStr | None = None
    address: str = Field(default="", max_length=300)
    gstin: str | None = Field(default=None, max_length=20)

    @field_validator("name", "contact_person", "phone", "address")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("gstin")
    @classmethod
    def validate_gstin(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip().upper()
        if not GSTIN_PATTERN.match(cleaned):
            raise ValueError("Enter a valid 15-character GSTIN or leave blank.")
        return cleaned


class SupplierUpdateRequest(CamelModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    contact_person: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    email: EmailStr | None = None
    address: str | None = Field(default=None, max_length=300)
    gstin: str | None = Field(default=None, max_length=20)
    is_active: bool | None = None

    @field_validator("gstin")
    @classmethod
    def validate_opt_gstin(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        if not cleaned:
            return None
        if not GSTIN_PATTERN.match(cleaned):
            raise ValueError("Enter a valid 15-character GSTIN or leave blank.")
        return cleaned


class SupplierRead(CamelModel):
    id: uuid.UUID
    name: str
    contact_person: str
    phone: str
    email: str | None
    address: str
    gstin: str | None
    is_active: bool
    purchase_count: int = 0
    created_at: datetime
    updated_at: datetime
