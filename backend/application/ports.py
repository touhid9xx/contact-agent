"""Application ports (typing.Protocol) + small DTOs.

Application imports domain only. Adapters in infrastructure/ implement these;
tests substitute fakes. Vendor exceptions (PyJWT, redis, SQLAlchemy) never
cross these boundaries — adapters translate them to domain exceptions.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from backend.domain.entities import User
from backend.domain.value_objects import Role, TenantId


@dataclass(frozen=True, slots=True)
class IssuedToken:
    token: str
    jti: str
    expires_at: datetime
    expires_in: int


@dataclass(frozen=True, slots=True)
class TokenPair:
    access_token: str
    refresh_token: str
    expires_in: int


@dataclass(frozen=True, slots=True)
class TokenClaims:
    subject: UUID
    tenant_id: TenantId
    role: Role
    token_type: str
    jti: str
    expires_at: datetime


class UserRepositoryPort(Protocol):
    def create(self, user: User) -> User: ...

    def get_by_email(self, tenant_id: TenantId, email: str) -> User | None: ...

    def get_by_id(self, tenant_id: TenantId, user_id: UUID) -> User | None: ...


class PasswordHasherPort(Protocol):
    def hash(self, password: str) -> str: ...

    def verify(self, password: str, password_hash: str) -> bool: ...


class TokenIssuerPort(Protocol):
    def create_access_token(
        self, *, user_id: UUID, tenant_id: TenantId, role: Role
    ) -> IssuedToken: ...

    def create_refresh_token(
        self, *, user_id: UUID, tenant_id: TenantId, role: Role
    ) -> IssuedToken: ...

    def decode_access_token(self, token: str) -> TokenClaims: ...

    def decode_refresh_token(self, token: str) -> TokenClaims: ...


class RefreshBlacklistPort(Protocol):
    def revoke(self, jti: str, ttl_seconds: int) -> None: ...

    def is_revoked(self, jti: str) -> bool: ...
