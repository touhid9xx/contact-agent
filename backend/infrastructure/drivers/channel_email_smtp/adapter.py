"""SMTP email channel (smtp4dev in dev, real SMTP in prod).

Retry 3x exponential backoff + jitter; pybreaker opens after fail_max
consecutive failed sends (reset after reset_timeout seconds).
"""

import smtplib
import time
from collections.abc import Callable
from email.message import EmailMessage
from typing import Any

from pybreaker import CircuitBreaker, CircuitBreakerError

from backend.application.ports import SendResult
from backend.infrastructure.external.retry import run_with_retry


class SmtpEmailChannel:
    def __init__(
        self,
        *,
        host: str,
        port: int,
        from_address: str,
        use_tls: bool = False,
        username: str = "",
        password: str = "",
        breaker_fail_max: int = 5,
        breaker_reset_timeout: int = 60,
        sleep_fn: Callable[[float], None] = time.sleep,
        smtp_factory: Callable[..., Any] = smtplib.SMTP,
    ) -> None:
        self._host = host
        self._port = port
        self._from_address = from_address
        self._use_tls = use_tls
        self._username = username
        self._password = password
        self._sleep_fn = sleep_fn
        self._smtp_factory = smtp_factory
        self._breaker = CircuitBreaker(
            fail_max=breaker_fail_max, reset_timeout=breaker_reset_timeout
        )

    def send(self, *, recipient: str, subject: str, body: str) -> SendResult:
        try:
            self._breaker.call(
                lambda: run_with_retry(
                    lambda: self._send_once(recipient=recipient, subject=subject, body=body),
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

    def _send_once(self, *, recipient: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"] = self._from_address
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(body)
        with self._smtp_factory(self._host, self._port, timeout=10) as smtp:
            if self._use_tls:
                smtp.starttls()
            if self._username:
                smtp.login(self._username, self._password)
            smtp.send_message(message)
