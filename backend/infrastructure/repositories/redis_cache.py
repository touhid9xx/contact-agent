"""Redis cache adapter (db 0, namespaced keys, TTL-bound)."""

from redis import Redis

_KEY_PREFIX = "contract-agent:cache:"


class RedisCache:
    def __init__(self, client: Redis) -> None:
        self._client = client

    def get(self, key: str) -> str | None:
        value = self._client.get(f"{_KEY_PREFIX}{key}")
        return str(value) if value is not None else None

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        self._client.set(f"{_KEY_PREFIX}{key}", value, ex=max(1, ttl_seconds))

    def set_if_absent(self, key: str, value: str, ttl_seconds: int) -> bool:
        result = self._client.set(f"{_KEY_PREFIX}{key}", value, nx=True, ex=max(1, ttl_seconds))
        return bool(result)

    def delete(self, key: str) -> None:
        self._client.delete(f"{_KEY_PREFIX}{key}")
