"""Domain value objects. Pure Python (frozen dataclasses / StrEnum)."""

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


@dataclass(frozen=True, slots=True)
class TenantId:
    """Tenant identity. Every aggregate row and JWT carries one."""

    value: UUID

    def __str__(self) -> str:
        return str(self.value)


class Role(StrEnum):
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"
