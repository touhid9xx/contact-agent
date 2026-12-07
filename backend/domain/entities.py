"""Domain entities. Plain dataclasses — no ORM, no pydantic, no I/O."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from backend.domain.value_objects import Role, TenantId


@dataclass(frozen=True, slots=True)
class User:
    id: UUID
    tenant_id: TenantId
    email: str
    hashed_password: str
    role: Role
    is_active: bool
    created_at: datetime
