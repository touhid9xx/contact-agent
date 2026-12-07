"""Login: verify credentials, mint access+refresh pair.

Unknown email and wrong password raise the SAME AuthenticationError, and a
dummy Argon2 verify runs on the unknown-user path so timing does not reveal
whether an account exists.
"""

from uuid import UUID

from backend.application.ports import (
    PasswordHasherPort,
    TokenIssuerPort,
    TokenPair,
    UserRepositoryPort,
)
from backend.domain.exceptions import AuthenticationError
from backend.domain.value_objects import TenantId

# Argon2id hash of a nonsense string, used ONLY for timing equalization.
_DUMMY_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$KAUAYMz53xvDOIfQunfOWQ$"
    "JQ85G7n1IjwnVYc30miZs+Dr8oRRMWv/J8fBLug3vfE"
)


class LoginUser:
    def __init__(
        self,
        user_repo: UserRepositoryPort,
        password_hasher: PasswordHasherPort,
        token_issuer: TokenIssuerPort,
    ) -> None:
        self._user_repo = user_repo
        self._password_hasher = password_hasher
        self._token_issuer = token_issuer

    async def execute(self, *, tenant_id: UUID, email: str, password: str) -> TokenPair:
        user = self._user_repo.get_by_email(TenantId(tenant_id), email.strip().lower())
        if user is None or not user.is_active:
            self._password_hasher.verify(password, _DUMMY_HASH)
            raise AuthenticationError("invalid email or password")
        if not self._password_hasher.verify(password, user.hashed_password):
            raise AuthenticationError("invalid email or password")
        access = self._token_issuer.create_access_token(
            user_id=user.id, tenant_id=user.tenant_id, role=user.role
        )
        refresh = self._token_issuer.create_refresh_token(
            user_id=user.id, tenant_id=user.tenant_id, role=user.role
        )
        return TokenPair(
            access_token=access.token,
            refresh_token=refresh.token,
            expires_in=access.expires_in,
        )
