"""Health probes, mounted at the ROOT (not /api/v1) per the B1 gate URLs.

B1 probes are TCP-socket reachability checks (no client libraries yet):
db/redis/kafka/smtp flags turn True once the Docker services are up.
Later stages replace each shallow probe with a real client check behind the
component, keeping these exact response shapes.
"""

import socket
from typing import Annotated, Any
from urllib.parse import urlparse

from fastapi import APIRouter, Depends

from backend.core.config import Settings
from backend.interfaces.deps import get_settings

router = APIRouter(tags=["health"])


def _tcp_reachable(host: str, port: int, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _host_port_from_url(url: str, default_port: int) -> tuple[str, int]:
    parsed = urlparse(url)
    host = parsed.hostname or "localhost"
    port = parsed.port or default_port
    return host, port


def _host_port_from_brokers(brokers: str) -> tuple[str, int]:
    first = brokers.split(",")[0].strip()
    if ":" in first:
        host, _, port_text = first.rpartition(":")
        try:
            return host or "localhost", int(port_text)
        except ValueError:
            return first, 9092
    return first or "localhost", 9092


def _llm_ok(settings: Settings) -> bool:
    if settings.llm_adapter == "fake":
        return True
    # Config probe only: "ready" means a token is present. A live HTTP probe
    # is deferred (B11 decision #43); the adapter path itself is unit-tested.
    return bool(settings.opencode_api_token.get_secret_value())


def _components(settings: Settings) -> dict[str, bool]:
    redis_host, redis_port = _host_port_from_url(settings.redis_cache_url, 6379)
    kafka_host, kafka_port = _host_port_from_brokers(settings.kafka_bootstrap_servers)
    return {
        "db": _tcp_reachable(settings.postgres_host, settings.postgres_port),
        "redis": _tcp_reachable(redis_host, redis_port),
        "kafka": _tcp_reachable(kafka_host, kafka_port),
        "smtp": _tcp_reachable(settings.email_host, settings.email_port),
        "llm": _llm_ok(settings),
    }


def _status(ok: bool) -> str:
    return "ok" if ok else "degraded"


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
def readyz(settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, Any]:
    components = _components(settings)
    return {
        "status": _status(all(components.values())),
        "components": components,
    }


@router.get("/health/db")
def health_db(settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, Any]:
    ok = _tcp_reachable(settings.postgres_host, settings.postgres_port)
    return {"db": ok, "status": _status(ok)}


@router.get("/health/kafka")
def health_kafka(settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, Any]:
    host, port = _host_port_from_brokers(settings.kafka_bootstrap_servers)
    ok = _tcp_reachable(host, port)
    return {"kafka": ok, "status": _status(ok)}


@router.get("/health/redis")
def health_redis(settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, Any]:
    host, port = _host_port_from_url(settings.redis_cache_url, 6379)
    ok = _tcp_reachable(host, port)
    return {"redis": ok, "status": _status(ok)}


@router.get("/health/llm")
def health_llm(settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, Any]:
    ok = _llm_ok(settings)
    return {
        "llm": ok,
        "status": _status(ok),
        "adapter": settings.llm_adapter,
        "model": settings.llm_model,
    }
