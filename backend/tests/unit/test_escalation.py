"""TriggerEscalations + ResolveEscalation with fake ports; Celery config."""

from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from backend.application.use_cases.trigger_escalation import TriggerEscalations
from backend.core.config import Settings
from backend.domain.entities import Contract, CustomerResponse, Escalation, Notification
from backend.domain.value_objects import (
    Channel,
    ContractStatus,
    EscalationStatus,
    NotificationStatus,
    TenantId,
)
from backend.infrastructure.external.celery_queue import make_celery_app

TENANT = TenantId(uuid4())
NOW = datetime(2026, 12, 7, 12, tzinfo=UTC)
TODAY = date(2026, 12, 7)


def _contract(contract_id: UUID) -> Contract:
    return Contract(
        id=contract_id,
        tenant_id=TENANT,
        uploaded_by=uuid4(),
        status=ContractStatus.NOTIFIED,
        pdf_sha256="a" * 64,
        pdf_path="./x.pdf",
        start_date=None,
        end_date=date(2027, 1, 6),
        version=2,
        created_at=NOW,
        updated_at=NOW,
    )


class FakeContracts:
    def __init__(self, contracts: dict[UUID, Contract]) -> None:
        self._contracts = contracts

    def get_by_id_any_tenant(self, contract_id: UUID) -> Contract | None:
        return self._contracts.get(contract_id)


class FakeNotifications:
    def __init__(self, notifications: list[Notification]) -> None:
        self._notifications = notifications

    def list_by_status(
        self, status: NotificationStatus, *, limit: int = 100, offset: int = 0
    ) -> list[Notification]:
        matched = [n for n in self._notifications if n.status is status]
        return matched[offset : offset + limit]

    def count_by_channel(self, tenant_id: TenantId, channel: Channel) -> int:
        return sum(1 for n in self._notifications if n.channel is channel)

    def delete_older_than(self, cutoff: Any, *, dry_run: bool = False) -> int:
        return 0


class FakeResponses:
    def __init__(self, responses: list[CustomerResponse]) -> None:
        self._responses = responses

    def list_by_contract(self, contract_id: UUID) -> list[CustomerResponse]:
        return [r for r in self._responses if r.contract_id == contract_id]


class FakeEscalations:
    def __init__(self) -> None:
        self.created: list[Escalation] = []

    def get_open(self, contract_id: UUID) -> Escalation | None:
        return next(
            (
                e
                for e in self.created
                if e.contract_id == contract_id and e.status is EscalationStatus.OPEN
            ),
            None,
        )

    def create(self, escalation: Escalation) -> Escalation:
        self.created.append(escalation)
        return escalation

    def get_by_id(self, escalation_id: UUID) -> Escalation | None:
        return next((e for e in self.created if e.id == escalation_id), None)

    def list_by_tenant(
        self,
        tenant_id: TenantId,
        *,
        status: EscalationStatus | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Escalation]:
        return list(self.created)

    def count_by_tenant(
        self, tenant_id: TenantId, *, status: EscalationStatus | None = None
    ) -> int:
        return len(self.created)

    def update(self, escalation: Escalation) -> Escalation:
        self.created = [escalation if e.id == escalation.id else e for e in self.created]
        return escalation

    def list_by_contract(self, contract_id: UUID) -> list[Escalation]:
        return [e for e in self.created if e.contract_id == contract_id]


class FakeAudit:
    def __init__(self) -> None:
        self.entries: list[Any] = []

    def create(self, entry: Any) -> Any:
        self.entries.append(entry)
        return entry

    def list_by_tenant(
        self, tenant_id: TenantId, *, limit: int = 100, offset: int = 0
    ) -> list[Any]:
        return list(self.entries)

    def list_by_entity(self, entity: str, entity_id: UUID) -> list[Any]:
        return [e for e in self.entries if e.entity == entity and e.entity_id == entity_id]

    def delete_older_than(self, cutoff: Any, *, dry_run: bool = False) -> int:
        return 0


class FakeBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict[str, Any]]] = []

    def publish(self, topic: str, key: str, payload: dict[str, Any]) -> None:
        self.events.append((topic, key, payload))


class FakeMetrics:
    def __init__(self) -> None:
        self.escalations = 0

    def record_extraction(self, confidence: float) -> None: ...

    def record_notification(self, channel: str, status: str) -> None: ...

    def record_escalation(self) -> None:
        self.escalations += 1

    def record_agent_decision(self, outcome: str) -> None: ...

    def record_voice_call(self, amd_result: str) -> None: ...


def _stack(
    *,
    notifications: list[Notification],
    responses: list[CustomerResponse],
    contracts: dict[UUID, Contract],
) -> tuple[TriggerEscalations, FakeEscalations, FakeBus, FakeMetrics]:
    escalations = FakeEscalations()
    bus = FakeBus()
    metrics = FakeMetrics()
    scanner = TriggerEscalations(
        contract_repo=FakeContracts(contracts),  # type: ignore[arg-type]
        notification_repo=FakeNotifications(notifications),  # type: ignore[arg-type]
        response_repo=FakeResponses(responses),  # type: ignore[arg-type]
        escalation_repo=escalations,
        audit_repo=FakeAudit(),
        event_bus=bus,
        metrics=metrics,
        response_window_days=14,
    )
    return scanner, escalations, bus, metrics


def _sent(contract_id: UUID, *, days_ago: int) -> Notification:
    return Notification(
        id=uuid4(),
        contract_id=contract_id,
        template="T-14",
        channel=Channel.EMAIL,
        scheduled_date=(TODAY - timedelta(days=days_ago)),
        status=NotificationStatus.SENT,
        sent_at=datetime.now(UTC) - timedelta(days=days_ago),
        version=2,
    )


@pytest.mark.asyncio
async def test_creates_escalation_after_14_day_silence() -> None:
    contract = _contract(uuid4())
    scanner, escalations, bus, metrics = _stack(
        notifications=[_sent(contract.id, days_ago=20)],
        responses=[],
        contracts={contract.id: contract},
    )
    summary = await scanner.execute(today=TODAY)
    assert summary.created == 1
    assert escalations.created[0].reason.startswith("no customer response within 14 days")
    assert bus.events[0][0] == "escalation.triggered"
    assert metrics.escalations == 1


@pytest.mark.asyncio
async def test_no_escalation_when_customer_responded() -> None:
    contract = _contract(uuid4())
    sent = _sent(contract.id, days_ago=20)
    sent_at = sent.sent_at
    assert sent_at is not None
    response = CustomerResponse(
        id=uuid4(),
        contract_id=contract.id,
        channel=Channel.EMAIL,
        payload={"text": "thanks"},
        received_at=sent_at + timedelta(days=1),
    )
    scanner, escalations, _bus, _metrics = _stack(
        notifications=[sent], responses=[response], contracts={contract.id: contract}
    )
    summary = await scanner.execute(today=TODAY)
    assert summary.created == 0
    assert escalations.created == []


@pytest.mark.asyncio
async def test_recent_send_and_open_escalation_skip() -> None:
    contract = _contract(uuid4())
    recent = _sent(contract.id, days_ago=3)
    scanner, escalations, _bus, _metrics = _stack(
        notifications=[recent], responses=[], contracts={contract.id: contract}
    )
    assert (await scanner.execute(today=TODAY)).created == 0

    old = _sent(contract.id, days_ago=20)
    scanner2, escalations2, _b2, _m2 = _stack(
        notifications=[old], responses=[], contracts={contract.id: contract}
    )
    first = await scanner2.execute(today=TODAY)
    second = await scanner2.execute(today=TODAY)
    assert first.created == 1
    assert second.created == 0
    assert second.already_open == 1
    assert len(escalations2.created) == 1


def test_celery_app_config_and_beat_schedule() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_adapter="fake",
        kafka_consumer_enabled=False,
        scheduler_enabled=False,
    )
    app = make_celery_app(settings)
    assert app.main == "contract_agent"
    assert "redis" in app.conf.broker_url
    assert "escalation-scan-hourly" in app.conf.beat_schedule
    assert (
        app.conf.beat_schedule["escalation-scan-hourly"]["task"]
        == "contract_agent.scan_escalations"
    )
    assert "contract_agent.scan_escalations" in app.tasks
