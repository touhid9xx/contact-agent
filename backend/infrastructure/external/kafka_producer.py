"""Kafka event producer (confluent-kafka, sync — matches sync adapters).

Publishes domain events as JSON. Topic names are exact (§4):
contract.ingested, fields.extracted, field.needs_review, notification.sent,
notification.failed, customer.responded, escalation.triggered.
"""

import json
from typing import Any, Protocol, cast

from confluent_kafka import Producer

from backend.domain.exceptions import EventStreamError


class _ProducerLike(Protocol):
    def produce(self, topic: str, key: bytes, value: bytes) -> None: ...

    def poll(self, timeout: float) -> int: ...

    def flush(self, timeout: float) -> int: ...


class ConfluentKafkaProducer:
    def __init__(
        self,
        bootstrap_servers: str,
        client_id: str,
        producer: _ProducerLike | None = None,
    ) -> None:
        self._producer: _ProducerLike = cast(
            _ProducerLike,
            producer
            or Producer(
                {
                    "bootstrap.servers": bootstrap_servers,
                    "client.id": client_id,
                    "enable.idempotence": True,
                    "acks": "all",
                }
            ),
        )

    def publish(self, topic: str, key: str, payload: dict[str, Any]) -> None:
        value = json.dumps(payload, sort_keys=True).encode("utf-8")
        try:
            self._producer.produce(topic, key=key.encode("utf-8"), value=value)
            self._producer.poll(0)
            remaining = self._producer.flush(5)
        except Exception as exc:
            raise EventStreamError(f"failed to publish to {topic}") from exc
        if remaining:
            raise EventStreamError(f"failed to publish to {topic}: {remaining} message(s) pending")
