"""Redis refresh-token blacklist (sync client injected by composition).

Keys are namespaced and TTL-bound to the revoked token's remaining lifetime:
contract-agent:auth:blacklist:<jti>
"""

from redis import Redis

_KEY_PREFIX = "contract-agent:auth:blacklist:"


class RedisRefreshBlacklist:
    def __init__(self, client: Redis) -> None:
        self._client = client

    def revoke(self, jti: str, ttl_seconds: int) -> None:
        self._client.set(f"{_KEY_PREFIX}{jti}", "1", ex=max(1, ttl_seconds))

    def is_revoked(self, jti: str) -> bool:
        return bool(self._client.exists(f"{_KEY_PREFIX}{jti}"))
