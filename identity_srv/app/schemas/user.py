"""User request/response schemas."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


class UserCreate(BaseModel):
    """Schema for registration."""

    email: EmailStr
    password: str = Field(..., min_length=8)


class UserResponse(BaseModel):
    """Schema for user in responses (no password)."""

    id: int
    email: str
    created_at: datetime

    model_config = {"from_attributes": True}
