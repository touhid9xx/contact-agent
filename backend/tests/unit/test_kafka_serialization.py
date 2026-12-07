"""Kafka producer serialization (fake confluent producer, no broker)."""

import json

import pytest
from backend.domain.exceptions import EventStreamError
from backend.infrastructure.external.kafka_producer import ConfluentKafkaProducer


class FakeProducer:
    def __init__(self, *, flush_remaining: int = 0, fail: bool = False) -> None:
        self.produced: list[tuple[str, bytes, bytes]] = []
        self._flush_remaining = flush_remaining
        self._fail = fail

    def produce(self, topic: str, key: bytes, value: bytes) -> None:
        if self._fail:
            raise RuntimeError("broker down")
        self.produced.append((topic, key, value))

    def poll(self, timeout: float) -> int:
        return 0

    def flush(self, timeout: float) -> int:
        return self._flush_remaining


def test_producer_serializes_event_json_with_exact_topic_and_key() -> None:
    fake = FakeProducer()
    producer = ConfluentKafkaProducer("localhost:9092", "test-client", producer=fake)
    payload = {"event": "contract.ingested", "contract_id": "abc-123", "n": 1}
    producer.publish("contract.ingested", key="abc-123", payload=payload)

    assert len(fake.produced) == 1
    topic, key, value = fake.produced[0]
    assert topic == "contract.ingested"
    assert key == b"abc-123"
    assert json.loads(value.decode("utf-8")) == payload


def test_producer_pending_flush_raises_event_stream_error() -> None:
    producer = ConfluentKafkaProducer(
        "localhost:9092", "test-client", producer=FakeProducer(flush_remaining=1)
    )
    with pytest.raises(EventStreamError):
        producer.publish("contract.ingested", key="k", payload={"event": "contract.ingested"})


def test_producer_broker_failure_translated_to_domain_error() -> None:
    producer = ConfluentKafkaProducer(
        "localhost:9092", "test-client", producer=FakeProducer(fail=True)
    )
    with pytest.raises(EventStreamError):
        producer.publish("contract.ingested", key="k", payload={"event": "contract.ingested"})
