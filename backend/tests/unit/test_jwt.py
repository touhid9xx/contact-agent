"""Hasher + JWT issuer adapter behavior (pure in-process, no I/O)."""

from uuid import uuid4

import pytest
from backend.core.security import create_token
from backend.domain.exceptions import AuthenticationError
from backend.domain.value_objects import Role, TenantId
from backend.infrastructure.external.argon2_password_hasher import Argon2PasswordHasher
from backend.infrastructure.external.jwt_token_issuer import JwtTokenIssuer

SECRET = "unit-test-secret"
TENANT = TenantId(uuid4())
USER_ID = uuid4()


def _issuer(secret: str = SECRET) -> JwtTokenIssuer:
    return JwtTokenIssuer(secret_key=secret)


def test_argon2_hasher_roundtrip() -> None:
    hasher = Argon2PasswordHasher()
    hashed = hasher.hash("Str0ng!Passw0rd")
    assert hashed != "Str0ng!Passw0rd"
    assert hasher.verify("Str0ng!Passw0rd", hashed) is True
    assert hasher.verify("wrong-password", hashed) is False
    assert hasher.verify("anything", "not-a-real-hash") is False


def test_issuer_mints_decodable_access_and_refresh() -> None:
    issuer = _issuer()
    access = issuer.create_access_token(user_id=USER_ID, tenant_id=TENANT, role=Role.OPERATOR)
    refresh = issuer.create_refresh_token(user_id=USER_ID, tenant_id=TENANT, role=Role.OPERATOR)

    access_claims = issuer.decode_access_token(access.token)
    assert access_claims.subject == USER_ID
    assert access_claims.tenant_id == TENANT
    assert access_claims.role is Role.OPERATOR
    assert access_claims.token_type == "access"
    assert access_claims.jti == access.jti
    assert access.expires_in == 15 * 60

    refresh_claims = issuer.decode_refresh_token(refresh.token)
    assert refresh_claims.token_type == "refresh"
    assert refresh.expires_in == 7 * 86_400
    assert access.jti != refresh.jti


def test_token_types_are_not_interchangeable() -> None:
    issuer = _issuer()
    access = issuer.create_access_token(user_id=USER_ID, tenant_id=TENANT, role=Role.VIEWER)
    refresh = issuer.create_refresh_token(user_id=USER_ID, tenant_id=TENANT, role=Role.VIEWER)
    with pytest.raises(AuthenticationError):
        issuer.decode_refresh_token(access.token)
    with pytest.raises(AuthenticationError):
        issuer.decode_access_token(refresh.token)


def test_expired_token_rejected() -> None:
    issuer = _issuer()
    expired = create_token(
        subject=str(USER_ID),
        tenant_id=str(TENANT),
        role="viewer",
        token_type="access",
        secret_key=SECRET,
        expires_seconds=-10,
    )
    with pytest.raises(AuthenticationError):
        issuer.decode_access_token(expired)


def test_tampered_token_rejected() -> None:
    issuer = _issuer()
    issued = issuer.create_access_token(user_id=USER_ID, tenant_id=TENANT, role=Role.VIEWER)
    tampered = issued.token[:-2] + ("aa" if not issued.token.endswith("aa") else "bb")
    with pytest.raises(AuthenticationError):
        issuer.decode_access_token(tampered)


def test_wrong_secret_rejected() -> None:
    issuer = _issuer()
    other = _issuer(secret="different-secret")
    issued = issuer.create_access_token(user_id=USER_ID, tenant_id=TENANT, role=Role.VIEWER)
    with pytest.raises(AuthenticationError):
        other.decode_access_token(issued.token)
