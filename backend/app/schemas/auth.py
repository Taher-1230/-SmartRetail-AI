import uuid
from datetime import datetime
from typing import Literal

from pydantic import EmailStr, Field

from app.schemas.common import CamelModel


class LoginRequest(CamelModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserRead(CamelModel):
    id: uuid.UUID
    name: str
    email: EmailStr
    role: Literal["admin", "employee"]
    is_active: bool
    is_demo: bool
    created_at: datetime


class LoginResponse(CamelModel):
    user: UserRead
    token_type: str = "bearer"
