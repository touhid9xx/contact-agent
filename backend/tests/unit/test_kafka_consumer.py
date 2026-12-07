"""Consumer poll-batch parsing + process_available commit semantics (fakes)."""

import json
from typing import Any

from backend.infrastructure.external.kafka_consumer import (
    ConfluentContractConsumer,
    process_available,
)


class FakeMessage:
    def __init__(self, value: bytes | None, *, error: str | None = None) -> None:
        self._value = value
        self._error = error

    def error(self) -> str | None:
        return self._error

    def value(self) -> bytes:
        return self._value or b""


class FakeConsumer:
    def __init__(self, messages: list[FakeMessage | None]) -> None:
        self._messages = list(messages)
        self.committed = False
        self.closed = False

    def poll(self, timeout: float) -> FakeMessage | None:
        if self._messages:
            return self._messages.pop(0)
        return None

    def commit(self, asynchronous: bool = False) -> None:
        self.committed = True

    def close(self) -> None:
        self.closed = True


def _consumer_with(
    messages: list[FakeMessage | None],
) -> tuple[ConfluentContractConsumer, FakeConsumer]:
    fake = FakeConsumer(messages)
    consumer = ConfluentContractConsumer("localhost:9092", "g1", "contract.ingested", consumer=fake)
    return consumer, fake


def test_poll_batch_decodes_payloads_and_skips_bad_ones() -> None:
    good = json.dumps({"contract_id": "abc"}).encode()
    consumer, _fake = _consumer_with(
        [FakeMessage(good), FakeMessage(b"not-json"), FakeMessage(None, error="boom")]
    )
    batch = consumer.poll_batch(timeout_seconds=0.01)
    assert batch == [{"contract_id": "abc"}]


def test_process_available_handles_batch_and_commits() -> None:
    first = json.dumps({"contract_id": "one"}).encode()
    second = json.dumps({"contract_id": "two"}).encode()
    consumer, fake = _consumer_with([FakeMessage(first), FakeMessage(second)])
    handled: list[dict[str, Any]] = []

    count = process_available(consumer, handled.append)

    assert count == 2
    assert handled == [{"contract_id": "one"}, {"contract_id": "two"}]
    assert fake.committed is True


def test_process_available_skips_poison_message_and_continues() -> None:
    first = json.dumps({"contract_id": "poison"}).encode()
    second = json.dumps({"contract_id": "good"}).encode()
    consumer, fake = _consumer_with([FakeMessage(first), FakeMessage(second)])
    handled: list[dict[str, Any]] = []

    def _handler(payload: dict[str, Any]) -> None:
        if payload["contract_id"] == "poison":
            raise ValueError("boom")
        handled.append(payload)

    count = process_available(consumer, _handler)

    assert count == 1
    assert handled == [{"contract_id": "good"}]
    assert fake.committed is True


def test_process_available_empty_batch_skips_commit() -> None:
    consumer, fake = _consumer_with([])
    assert process_available(consumer, lambda payload: None) == 0
    assert fake.committed is False
