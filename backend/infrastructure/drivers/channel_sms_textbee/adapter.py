"""textbee SMS channel (self-hosted simulator; NEVER Twilio free tier).

POST {base_url}/send {"to": ..., "message": ...} with optional Bearer key.
Retry 3x exponential backoff + jitter; pybreaker per provider.
"""

import time
from collections.abc import Callable
from typing import Any

import httpx
from pybreaker import CircuitBreaker, CircuitBreakerError

from backend.application.ports import SendResult
from backend.infrastructure.external.retry import run_with_retry


class TextbeeSmsChannel:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str = "",
        breaker_fail_max: int = 5,
        breaker_reset_timeout: int = 60,
        sleep_fn: Callable[[float], None] = time.sleep,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._sleep_fn = sleep_fn
        self._client = httpx.Client(base_url=base_url, transport=transport, timeout=10)
        self._breaker = CircuitBreaker(
            fail_max=breaker_fail_max, reset_timeout=breaker_reset_timeout
        )

    def send(self, *, recipient: str, subject: str, body: str) -> SendResult:
        message = body if not subject else f"{subject}\n{body}"
        try:
            self._breaker.call(
                lambda: run_with_retry(
                    lambda: self._send_once(recipient=recipient, message=message),
                    attempts=3,
                    base_delay_seconds=0.5,
                    sleep_fn=self._sleep_fn,
                )
            )
        except CircuitBreakerError:
            return SendResult(ok=False, error="circuit_open")
        except Exception as exc:
            return SendResult(ok=False, error=str(exc)[:200])
        return SendResult(ok=True)

    def _send_once(self, *, recipient: str, message: str) -> None:
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        response: Any = self._client.post(
            "/send", json={"to": recipient, "message": message}, headers=headers
        )
        response.raise_for_status()
