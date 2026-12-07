"""JWT issuer/decoder adapter over core.security (PyJWT).

Translates every PyJWT failure into domain AuthenticationError so the
application layer never imports jwt. Claims: sub, tenant_id, role, type,
jti, iat, exp (HS256; access 15 min / refresh 7 days via settings).
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import jwt

from backend.application.ports import IssuedToken, TokenClaims
from backend.core.security import create_token, decode_token
from backend.domain.exceptions import AuthenticationError
from backend.domain.value_objects import Role, TenantId


class JwtTokenIssuer:
    def __init__(
        self,
        *,
        secret_key: str,
        algorithm: str = "HS256",
        access_expires_minutes: int = 15,
        refresh_expires_days: int = 7,
    ) -> None:
        self._secret_key = secret_key
        self._algorithm = algorithm
        self._access_expires_minutes = access_expires_minutes
        self._refresh_expires_days = refresh_expires_days

    def _decode(self, token: str) -> dict[str, Any]:
        try:
            return decode_token(token, secret_key=self._secret_key, algorithm=self._algorithm)
        except jwt.PyJWTError as exc:
            raise AuthenticationError("invalid or expired token") from exc

    def _issued(self, token: str, expires_in: int) -> IssuedToken:
        claims = self._decode(token)
        return IssuedToken(
            token=token,
            jti=str(claims["jti"]),
            expires_at=datetime.fromtimestamp(int(claims["exp"]), tz=UTC),
            expires_in=expires_in,
        )

    def _claims(self, token: str, expected_type: str) -> TokenClaims:
        claims = self._decode(token)
        if claims.get("type") != expected_type:
            raise AuthenticationError(f"expected a {expected_type} token")
        try:
            return TokenClaims(
                subject=UUID(str(claims["sub"])),
                tenant_id=TenantId(UUID(str(claims["tenant_id"]))),
                role=Role(str(claims["role"])),
                token_type=expected_type,
                jti=str(claims["jti"]),
                expires_at=datetime.fromtimestamp(int(claims["exp"]), tz=UTC),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise AuthenticationError("malformed token claims") from exc

    def create_access_token(self, *, user_id: UUID, tenant_id: TenantId, role: Role) -> IssuedToken:
        expires_in = self._access_expires_minutes * 60
        token = create_token(
            subject=str(user_id),
            tenant_id=str(tenant_id),
            role=role.value,
            token_type="access",
            secret_key=self._secret_key,
            algorithm=self._algorithm,
            expires_seconds=expires_in,
        )
        return self._issued(token, expires_in=expires_in)

    def create_refresh_token(
        self, *, user_id: UUID, tenant_id: TenantId, role: Role
    ) -> IssuedToken:
        expires_in = self._refresh_expires_days * 86_400
        token = create_token(
            subject=str(user_id),
            tenant_id=str(tenant_id),
            role=role.value,
            token_type="refresh",
            secret_key=self._secret_key,
            algorithm=self._algorithm,
            expires_seconds=expires_in,
        )
        return self._issued(token, expires_in=expires_in)

    def decode_access_token(self, token: str) -> TokenClaims:
        return self._claims(token, "access")

    def decode_refresh_token(self, token: str) -> TokenClaims:
        return self._claims(token, "refresh")
