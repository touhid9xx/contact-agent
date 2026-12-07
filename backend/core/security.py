"""Argon2id password hashing + JWT helpers (completed in B2).

B1 provides working primitives only: hash/verify and access/refresh token
mint+decode. Login/refresh-rotation/RBAC/rate-limit land in B2.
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


def decode_token(token: str, *, secret_key: str, algorithm: str = "HS256") -> dict[str, Any]:
    decoded: dict[str, Any] = jwt.decode(token, secret_key, algorithms=[algorithm])
    return decoded
