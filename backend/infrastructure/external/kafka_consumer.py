"""Kafka consumer for contract.ingested -> extraction (sync poll loop).

The loop runs in a thread (asyncio.to_thread from composition/lifespan);
offsets commit only after the batch handler succeeds, so a crash replays
unprocessed events (extraction itself is idempotent per contract).
"""

import json
import time
from collections.abc import Callable
from typing import Any, Protocol, cast

from confluent_kafka import Consumer

from backend.core.logging import get_logger

logger = get_logger(__name__)


class _ConsumerLike(Protocol):
    def poll(self, timeout: float) -> Any: ...

    def commit(self, asynchronous: bool = ...) -> Any: ...

    def close(self) -> None: ...


class ConfluentContractConsumer:
    def __init__(
        self,
        bootstrap_servers: str,
        group_id: str,
        topic: str,
        consumer: _ConsumerLike | None = None,
    ) -> None:
        self._topic = topic
        if consumer is not None:
            self._consumer: _ConsumerLike = consumer
        else:
            raw_consumer = Consumer(
                {
                    "bootstrap.servers": bootstrap_servers,
                    "group.id": group_id,
                    "auto.offset.reset": "earliest",
                    "enable.auto.commit": False,
                }
            )
            raw_consumer.subscribe([topic])
            self._consumer = cast(_ConsumerLike, raw_consumer)

    def poll_batch(self, timeout_seconds: float = 1.0) -> list[dict[str, Any]]:
        deadline = time.monotonic() + timeout_seconds
        payloads: list[dict[str, Any]] = []
        while True:
            message = self._consumer.poll(0.25)
            if message is not None:
                error = message.error()
                if error:
                    logger.error("kafka_consume_error", error=str(error))
                else:
                    try:
                        decoded = json.loads(message.value().decode("utf-8"))
                    except (ValueError, UnicodeDecodeError, AttributeError):
                        logger.error("kafka_bad_payload", topic=self._topic)
                    else:
                        if isinstance(decoded, dict):
                            payloads.append(decoded)
            if time.monotonic() >= deadline:
                break
        return payloads

    def commit(self) -> None:
        self._consumer.commit(asynchronous=False)

    def close(self) -> None:
        self._consumer.close()


def process_available(
    consumer: ConfluentContractConsumer, handler: Callable[[dict[str, Any]], None]
) -> int:
    """Poll one batch, run handler per payload, commit offsets afterwards.

    Per-message isolation: a poison payload (e.g. undecryptable legacy rows)
    is logged and skipped so one bad message can never wedge the consumer
    head-of-line. Successfully handled count excludes skipped messages.
    """
    batch = consumer.poll_batch(1.0)
    handled = 0
    for payload in batch:
        try:
            handler(payload)
            handled += 1
        except Exception as exc:
            logger.error(
                "kafka_message_failed",
                error_type=type(exc).__name__,
                contract_id=str(payload.get("contract_id", "")),
            )
    if batch:
        consumer.commit()
    return handled
