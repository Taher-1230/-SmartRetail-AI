import uuid
from datetime import datetime

from pydantic import Field, field_validator

from app.schemas.common import CamelModel


class CategoryCreateRequest(CamelModel):
    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Category name must be at least 2 characters.")
        return cleaned


class CategoryRead(CamelModel):
    id: uuid.UUID
    name: str
    description: str | None
    created_at: datetime
