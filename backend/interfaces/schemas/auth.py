"""Auth request/response schemas (Pydantic v2).

Password policy (§6#19): min 12 chars, 1 upper, 1 lower, 1 digit, 1 symbol.
Responses never carry password material.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    # Accepts a tenant UUID string OR an organization name (resolved server-side).
    tenant_id: str = Field(min_length=1)
    email: EmailStr
    password: str = Field(min_length=12)

    @field_validator("password", mode="after")
    @classmethod
    def _enforce_password_policy(cls, value: str) -> str:
        if len(value) < 12:
            raise ValueError("password must be at least 12 characters long")
        if not any(char.isupper() for char in value):
            raise ValueError("password must contain at least one uppercase letter")
        if not any(char.islower() for char in value):
            raise ValueError("password must contain at least one lowercase letter")
        if not any(char.isdigit() for char in value):
            raise ValueError("password must contain at least one digit")
        if not any(not char.isalnum() for char in value):
            raise ValueError("password must contain at least one symbol")
        return value


class LoginRequest(BaseModel):
    # Accepts a tenant UUID string OR an organization name (resolved server-side).
    tenant_id: str = Field(min_length=1)
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    email: str
    role: str
    is_active: bool
    created_at: datetime

    @field_validator("tenant_id", mode="before")
    @classmethod
    def _unwrap_tenant_id(cls, value: object) -> object:
        # Domain TenantId VO -> plain UUID at the presentation boundary.
        return getattr(value, "value", value)


class TokenPairResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class LogoutResponse(BaseModel):
    status: Literal["logged_out"] = "logged_out"


class AdminCheckResponse(BaseModel):
    role: str
