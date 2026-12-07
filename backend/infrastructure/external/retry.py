"""Shared retry helper: exponential backoff + jitter (§9 retry policy)."""

import random
import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def run_with_retry(
    operation: Callable[[], T],
    *,
    attempts: int = 3,
    base_delay_seconds: float = 0.5,
    sleep_fn: Callable[[float], None] = time.sleep,
    jitter_fn: Callable[[], float] = random.random,
) -> T:
    """Run operation up to `attempts` times; re-raise the last error.

    Delay before retry i is base*2**i plus jitter in [0, base).
    """
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            return operation()
        except Exception as exc:
            last_error = exc
            if attempt < attempts - 1:
                delay = base_delay_seconds * (2**attempt) + jitter_fn() * base_delay_seconds
                sleep_fn(delay)
    assert last_error is not None
    raise last_error
