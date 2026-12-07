"""Refresh rotation: presented refresh token is revoked, a new pair issued.

The old refresh jti is blacklisted BEFORE the new pair is minted, so a
replayed old token can never succeed even if issuance then fails.
"""

from datetime import UTC, datetime

from backend.application.ports import (
    RefreshBlacklistPort,
    TokenIssuerPort,
    TokenPair,
    UserRepositoryPort,
)
from backend.domain.exceptions import AuthenticationError


class RefreshToken:
    def __init__(
        self,
        user_repo: UserRepositoryPort,
        token_issuer: TokenIssuerPort,
        refresh_blacklist: RefreshBlacklistPort,
    ) -> None:
        self._user_repo = user_repo
        self._token_issuer = token_issuer
        self._refresh_blacklist = refresh_blacklist

    async def execute(self, *, refresh_token: str) -> TokenPair:
        claims = self._token_issuer.decode_refresh_token(refresh_token)
        if self._refresh_blacklist.is_revoked(claims.jti):
            raise AuthenticationError("refresh token revoked")
        user = self._user_repo.get_by_id(claims.tenant_id, claims.subject)
        if user is None or not user.is_active:
            raise AuthenticationError("invalid or inactive user")

        remaining = int((claims.expires_at - datetime.now(UTC)).total_seconds())
        self._refresh_blacklist.revoke(claims.jti, max(1, remaining))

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
