"""Argon2id password hashing + JWT helpers (completed in B2).

B1 primitives (hash/verify, basic mint/decode) remain for compatibility;
create_token() is the full-claims mint used by the B2 token issuer adapter:
{sub, tenant_id, role, type, jti, iat, exp}.
"""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import jwt
from passlib.context import CryptContext

_password_context = CryptContext(schemes=["argon2"], deprecated="auto")


def hash_password(password: str) -> str:
    return str(_password_context.hash(password))


def verify_password(password: str, password_hash: str) -> bool:
    return bool(_password_context.verify(password, password_hash))


def create_access_token(
    *,
    subject: str,
    secret_key: str,
    algorithm: str = "HS256",
    expires_minutes: int = 15,
) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": subject,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=expires_minutes),
        "jti": uuid4().hex,
    }
    return str(jwt.encode(payload, secret_key, algorithm=algorithm))


def create_refresh_token(
    *,
    subject: str,
    secret_key: str,
    algorithm: str = "HS256",
    expires_days: int = 7,
) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": subject,
        "type": "refresh",
        "iat": now,
        "exp": now + timedelta(days=expires_days),
        "jti": uuid4().hex,
    }
    return str(jwt.encode(payload, secret_key, algorithm=algorithm))


def create_token(
    *,
    subject: str,
    tenant_id: str,
    role: str,
    token_type: str,
    secret_key: str,
    algorithm: str = "HS256",
    expires_seconds: int,
) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": subject,
        "tenant_id": tenant_id,
        "role": role,
        "type": token_type,
        "iat": now,
        "exp": now + timedelta(seconds=expires_seconds),
        "jti": uuid4().hex,
    }
    return str(jwt.encode(payload, secret_key, algorithm=algorithm))


def decode_token(token: str, *, secret_key: str, algorithm: str = "HS256") -> dict[str, Any]:
    decoded: dict[str, Any] = jwt.decode(token, secret_key, algorithms=[algorithm])
    return decoded
