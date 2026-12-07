"""Logout: blacklist the presented refresh token for its remaining lifetime."""

from datetime import UTC, datetime

from backend.application.ports import RefreshBlacklistPort, TokenIssuerPort


class LogoutUser:
    def __init__(
        self,
        token_issuer: TokenIssuerPort,
        refresh_blacklist: RefreshBlacklistPort,
    ) -> None:
        self._token_issuer = token_issuer
        self._refresh_blacklist = refresh_blacklist

    async def execute(self, *, refresh_token: str) -> None:
        claims = self._token_issuer.decode_refresh_token(refresh_token)
        remaining = int((claims.expires_at - datetime.now(UTC)).total_seconds())
        self._refresh_blacklist.revoke(claims.jti, max(1, remaining))
