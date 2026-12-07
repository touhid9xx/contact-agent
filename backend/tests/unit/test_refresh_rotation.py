"""Use-case behavior with FAKE ports (in-memory repo/hasher/blacklist).

The JWT issuer is the real in-process adapter (pure crypto, no I/O); all
stateful ports are fakes per §34 (no Redis/DB/network in unit tests).
"""

from uuid import UUID, uuid4

import pytest
from backend.application.ports import TokenIssuerPort
from backend.application.use_cases.login_user import LoginUser
from backend.application.use_cases.logout_user import LogoutUser
from backend.application.use_cases.refresh_token import RefreshToken
from backend.application.use_cases.register_user import RegisterUser
from backend.domain.entities import User
from backend.domain.exceptions import AuthenticationError, ConflictError
from backend.domain.value_objects import Role, TenantId
from backend.infrastructure.external.jwt_token_issuer import JwtTokenIssuer

TENANT = TenantId(uuid4())
EMAIL = "ada@example.com"
PASSWORD = "Str0ng!Passw0rd"


class FakeUserRepository:
    def __init__(self) -> None:
        self._by_key: dict[tuple[TenantId, str], User] = {}
        self._by_id: dict[UUID, User] = {}

    def create(self, user: User) -> User:
        self._by_key[(user.tenant_id, user.email)] = user
        self._by_id[user.id] = user
        return user

    def get_by_email(self, tenant_id: TenantId, email: str) -> User | None:
        return self._by_key.get((tenant_id, email))

    def get_by_id(self, tenant_id: TenantId, user_id: UUID) -> User | None:
        user = self._by_id.get(user_id)
        if user is None or user.tenant_id != tenant_id:
            return None
        return user


class FakePasswordHasher:
    def hash(self, password: str) -> str:
        return "fake$" + password[::-1]

    def verify(self, password: str, password_hash: str) -> bool:
        return password_hash == self.hash(password)


class FakeRefreshBlacklist:
    def __init__(self) -> None:
        self.revoked: set[str] = set()

    def revoke(self, jti: str, ttl_seconds: int) -> None:
        assert ttl_seconds > 0
        self.revoked.add(jti)

    def is_revoked(self, jti: str) -> bool:
        return jti in self.revoked


def _stack() -> tuple[RegisterUser, LoginUser, RefreshToken, LogoutUser, FakeUserRepository]:
    repo = FakeUserRepository()
    hasher = FakePasswordHasher()
    issuer: TokenIssuerPort = JwtTokenIssuer(secret_key="rotation-test-secret")
    blacklist = FakeRefreshBlacklist()
    return (
        RegisterUser(user_repo=repo, password_hasher=hasher),
        LoginUser(user_repo=repo, password_hasher=hasher, token_issuer=issuer),
        RefreshToken(user_repo=repo, token_issuer=issuer, refresh_blacklist=blacklist),
        LogoutUser(token_issuer=issuer, refresh_blacklist=blacklist),
        repo,
    )


async def _register_and_login(register: RegisterUser, login: LoginUser) -> tuple[User, str, str]:
    user = await register.execute(tenant_ref=str(TENANT.value), email=EMAIL, password=PASSWORD)
    pair = await login.execute(tenant_ref=str(TENANT.value), email=EMAIL, password=PASSWORD)
    return user, pair.access_token, pair.refresh_token


@pytest.mark.asyncio
async def test_register_duplicate_email_conflict() -> None:
    register, _, _, _, _ = _stack()
    await register.execute(tenant_ref=str(TENANT.value), email=EMAIL, password=PASSWORD)
    with pytest.raises(ConflictError):
        await register.execute(tenant_ref=str(TENANT.value), email=EMAIL, password=PASSWORD)


@pytest.mark.asyncio
async def test_login_wrong_password_and_unknown_email_raise_same_error() -> None:
    register, login, _, _, _ = _stack()
    await register.execute(tenant_ref=str(TENANT.value), email=EMAIL, password=PASSWORD)
    with pytest.raises(AuthenticationError):
        await login.execute(tenant_ref=str(TENANT.value), email=EMAIL, password="Wr0ng!Passw0rd")
    with pytest.raises(AuthenticationError):
        await login.execute(
            tenant_ref=str(TENANT.value), email="nobody@example.com", password=PASSWORD
        )


@pytest.mark.asyncio
async def test_refresh_rotates_and_old_token_is_rejected() -> None:
    register, login, refresh, _, _ = _stack()
    _, _, old_refresh = await _register_and_login(register, login)

    rotated = await refresh.execute(refresh_token=old_refresh)
    assert rotated.refresh_token != old_refresh
    assert rotated.access_token

    with pytest.raises(AuthenticationError):
        await refresh.execute(refresh_token=old_refresh)

    # The NEW refresh token works (rotation chain continues).
    again = await refresh.execute(refresh_token=rotated.refresh_token)
    assert again.refresh_token != rotated.refresh_token


@pytest.mark.asyncio
async def test_refresh_with_access_token_rejected() -> None:
    register, login, refresh, _, _ = _stack()
    _, access, _ = await _register_and_login(register, login)
    with pytest.raises(AuthenticationError):
        await refresh.execute(refresh_token=access)


@pytest.mark.asyncio
async def test_logout_revokes_refresh_token() -> None:
    register, login, refresh, logout, _ = _stack()
    _, _, refresh_token = await _register_and_login(register, login)
    await logout.execute(refresh_token=refresh_token)
    with pytest.raises(AuthenticationError):
        await refresh.execute(refresh_token=refresh_token)


@pytest.mark.asyncio
async def test_register_assigns_viewer_role() -> None:
    register, _, _, _, _ = _stack()
    user = await register.execute(tenant_ref=str(TENANT.value), email=EMAIL, password=PASSWORD)
    assert user.role is Role.VIEWER
    assert user.is_active is True
