"""Register a user (always role=viewer; admin promotion is out of B2 scope)."""

from datetime import UTC, datetime
from uuid import uuid4

from backend.application.ports import PasswordHasherPort, UserRepositoryPort
from backend.domain.entities import User
from backend.domain.exceptions import ConflictError
from backend.domain.value_objects import Role, TenantId


class RegisterUser:
    def __init__(self, user_repo: UserRepositoryPort, password_hasher: PasswordHasherPort) -> None:
        self._user_repo = user_repo
        self._password_hasher = password_hasher

    async def execute(self, *, tenant_ref: str, email: str, password: str) -> User:
        normalized_email = email.strip().lower()
        tenant = TenantId.resolve(tenant_ref)
        if self._user_repo.get_by_email(tenant, normalized_email) is not None:
            raise ConflictError("email already registered for this tenant")
        user = User(
            id=uuid4(),
            tenant_id=tenant,
            email=normalized_email,
            hashed_password=self._password_hasher.hash(password),
            role=Role.VIEWER,
            is_active=True,
            created_at=datetime.now(UTC),
        )
        return self._user_repo.create(user)
