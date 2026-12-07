"""DispatchNotification + channel adapters (retry/breaker, fake transports)."""

from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from backend.application.ports import SendResult
from backend.application.use_cases.dispatch_notification import DispatchNotification
from backend.domain.entities import Contract, CustomerConsent, ExtractedField, Notification
from backend.domain.value_objects import (
    Channel,
    ContractStatus,
    ExtractionMethod,
    FieldName,
    NotificationStatus,
    TenantId,
)
from backend.infrastructure.drivers.channel_email_smtp.adapter import SmtpEmailChannel
from backend.infrastructure.drivers.channel_sms_textbee.adapter import TextbeeSmsChannel

TENANT = TenantId(uuid4())
NOW = datetime(2026, 12, 7, 12, tzinfo=UTC)


class FakeSender:
    def __init__(self, results: list[SendResult]) -> None:
        self._results = list(results)
        self.calls: list[tuple[str, str, str]] = []

    def send(self, *, recipient: str, subject: str, body: str) -> SendResult:
        self.calls.append((recipient, subject, body))
        return self._results.pop(0) if self._results else SendResult(ok=True)


class FakeRegistry:
    def __init__(self, channels: dict[Channel, Any]) -> None:
        self._channels = channels

    def get(self, channel: Channel) -> Any:
        return self._channels[channel]


class FakeRenderer:
    def render(self, template: str, channel: Channel, context: dict[str, str]) -> tuple[str, str]:
        return (f"Subject {template}", f"Body for {context['contract_id']}")


class FakeMetrics:
    def __init__(self) -> None:
        self.notifications: list[tuple[str, str]] = []
        self.extractions: list[float] = []

    def record_extraction(self, confidence: float) -> None:
        self.extractions.append(confidence)

    def record_notification(self, channel: str, status: str) -> None:
        self.notifications.append((channel, status))

    def record_escalation(self) -> None:
        return None

    def record_agent_decision(self, outcome: str) -> None:
        return None

    def record_voice_call(self, amd_result: str) -> None:
        return None


class FakeEventBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict[str, Any]]] = []

    def publish(self, topic: str, key: str, payload: dict[str, Any]) -> None:
        self.events.append((topic, key, payload))


class FakeNotificationRepo:
    def __init__(self, notification: Notification) -> None:
        self._notification = notification

    def create(self, notification: Notification) -> Notification:
        self._notification = notification
        return notification

    def get_by_id(self, notification_id: UUID) -> Notification | None:
        return self._notification if notification_id == self._notification.id else None

    def find_by_unique_key(
        self, contract_id: UUID, template: str, scheduled_date: date
    ) -> Notification | None:
        current = self._notification
        if (
            current.contract_id == contract_id
            and current.template == template
            and current.scheduled_date == scheduled_date
        ):
            return current
        return None

    def upsert(self, notification: Notification) -> Notification:
        existing = self.find_by_unique_key(
            notification.contract_id, notification.template, notification.scheduled_date
        )
        return existing if existing is not None else self.create(notification)

    def list_by_contract(self, contract_id: UUID) -> list[Notification]:
        return [self._notification] if self._notification.contract_id == contract_id else []

    def list_by_status(
        self, status: NotificationStatus, *, limit: int = 100, offset: int = 0
    ) -> list[Notification]:
        return [self._notification] if self._notification.status is status else []

    def list_by_tenant(
        self,
        tenant_id: TenantId,
        *,
        status: NotificationStatus | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Notification]:
        return [self._notification]

    def count_by_tenant(
        self, tenant_id: TenantId, *, status: NotificationStatus | None = None
    ) -> int:
        return 1

    def daily_counts(self, tenant_id: TenantId, *, since: date) -> list[tuple[date, str, int]]:
        return []

    def update(self, notification: Notification) -> Notification:
        self._notification = replace(notification, version=notification.version + 1)
        return self._notification

    def count_by_channel(self, tenant_id: TenantId, channel: Channel) -> int:
        return 1 if self._notification.channel is channel else 0

    def delete_older_than(self, cutoff: date, *, dry_run: bool = False) -> int:
        return 0


class FakeContractRepo:
    def __init__(self, contract: Contract) -> None:
        self._contract = contract

    def create(self, contract: Contract) -> Contract:
        self._contract = contract
        return contract

    def get_by_id(self, tenant_id: TenantId, contract_id: UUID) -> Contract | None:
        if tenant_id == self._contract.tenant_id and contract_id == self._contract.id:
            return self._contract
        return None

    def get_by_id_any_tenant(self, contract_id: UUID) -> Contract | None:
        return self._contract if contract_id == self._contract.id else None

    def get_by_hash(self, tenant_id: TenantId, pdf_sha256: str) -> Contract | None:
        if tenant_id == self._contract.tenant_id and pdf_sha256 == self._contract.pdf_sha256:
            return self._contract
        return None

    def list_by_tenant(
        self,
        tenant_id: TenantId,
        *,
        status: ContractStatus | None = None,
        limit: int = 100,
        offset: int = 0,
        include_deleted: bool = False,
    ) -> list[Contract]:
        return [self._contract] if tenant_id == self._contract.tenant_id else []

    def count_by_tenant(
        self,
        tenant_id: TenantId,
        *,
        status: ContractStatus | None = None,
        include_deleted: bool = False,
    ) -> int:
        return 1 if tenant_id == self._contract.tenant_id else 0

    def list_by_status(
        self, status: ContractStatus, *, limit: int = 100, offset: int = 0
    ) -> list[Contract]:
        return [self._contract] if self._contract.status is status else []

    def update(self, contract: Contract) -> Contract:
        self._contract = contract
        return contract

    def delete(self, contract_id: UUID) -> bool:
        return contract_id == self._contract.id


class FakeFieldRepo:
    def __init__(self, fields: list[ExtractedField]) -> None:
        self._fields = fields

    def create(self, field: ExtractedField) -> ExtractedField:
        self._fields.append(field)
        return field

    def get_by_id(self, field_id: UUID) -> ExtractedField | None:
        return next((f for f in self._fields if f.id == field_id), None)

    def list_by_contract(self, contract_id: UUID) -> list[ExtractedField]:
        return [f for f in self._fields if f.contract_id == contract_id]

    def update(self, field: ExtractedField) -> ExtractedField:
        self._fields = [field if f.id == field.id else f for f in self._fields]
        return field

    def count_needs_review_by_tenant(self, tenant_id: TenantId) -> int:
        return sum(1 for f in self._fields if f.needs_review)


class FakeConsentRepo:
    def __init__(self, consent: CustomerConsent | None) -> None:
        self._consent = consent

    def create(self, consent: CustomerConsent) -> CustomerConsent:
        self._consent = consent
        return consent

    def get_active(self, contract_id: UUID, channel: Channel) -> CustomerConsent | None:
        if self._consent is None:
            return None
        if self._consent.contract_id == contract_id and self._consent.channel is channel:
            return self._consent
        return None

    def list_by_contract(self, contract_id: UUID) -> list[CustomerConsent]:
        return [self._consent] if self._consent and self._consent.contract_id == contract_id else []

    def update(self, consent: CustomerConsent) -> CustomerConsent:
        self._consent = consent
        return consent


def _contract() -> Contract:
    return Contract(
        id=uuid4(),
        tenant_id=TENANT,
        uploaded_by=uuid4(),
        status=ContractStatus.SCHEDULED,
        pdf_sha256="a" * 64,
        pdf_path="./x.pdf",
        start_date=date(2026, 1, 1),
        end_date=date(2027, 1, 1),
        version=3,
        created_at=NOW,
        updated_at=NOW,
    )


def _notification(contract_id: UUID, *, channel: Channel = Channel.EMAIL) -> Notification:
    return Notification(
        id=uuid4(),
        contract_id=contract_id,
        template="T-30",
        channel=channel,
        scheduled_date=date(2026, 12, 7),
        status=NotificationStatus.SCHEDULED,
        sent_at=None,
        version=1,
    )


def _field(contract_id: UUID, name: FieldName, value: str) -> ExtractedField:
    return ExtractedField(
        id=uuid4(),
        contract_id=contract_id,
        field_name=name,
        value=value,
        confidence=0.95,
        method=ExtractionMethod.REGEX,
        source_span=value,
        needs_review=False,
        version=1,
        created_at=NOW,
    )


def _dispatch_stack(
    *,
    sender: FakeSender,
    consent: CustomerConsent | None,
    fields: list[ExtractedField],
    contract: Contract,
    notification: Notification,
) -> tuple[DispatchNotification, FakeEventBus, FakeMetrics]:
    bus = FakeEventBus()
    metrics = FakeMetrics()
    dispatch = DispatchNotification(
        notification_repo=FakeNotificationRepo(notification),
        contract_repo=FakeContractRepo(contract),
        field_repo=FakeFieldRepo(fields),
        consent_repo=FakeConsentRepo(consent),
        channel_registry=FakeRegistry({Channel.EMAIL: sender, Channel.SMS: sender}),
        template_renderer=FakeRenderer(),
        event_bus=bus,
        metrics=metrics,
    )
    return dispatch, bus, metrics


def _consent(contract_id: UUID) -> CustomerConsent:
    return CustomerConsent(
        id=uuid4(),
        contract_id=contract_id,
        channel=Channel.EMAIL,
        granted_at=NOW,
        revoked_at=None,
        ip_address="203.0.113.9",
    )


@pytest.mark.asyncio
async def test_dispatch_success_marks_sent_and_emits_event() -> None:
    contract = _contract()
    notification = _notification(contract.id)
    sender = FakeSender([SendResult(ok=True)])
    dispatch, bus, metrics = _dispatch_stack(
        sender=sender,
        consent=_consent(contract.id),
        fields=[_field(contract.id, FieldName.EMAIL, "ada@example.com")],
        contract=contract,
        notification=notification,
    )
    updated = await dispatch.execute(tenant_id=TENANT.value, notification_id=notification.id)

    assert updated.status is NotificationStatus.SENT
    assert updated.sent_at is not None
    assert sender.calls[0][0] == "ada@example.com"
    assert bus.events[0][0] == "notification.sent"
    assert metrics.notifications == [("email", "sent")]


@pytest.mark.asyncio
async def test_dispatch_failure_marks_failed_with_reason() -> None:
    contract = _contract()
    notification = _notification(contract.id)
    sender = FakeSender([SendResult(ok=False, error="smtp down")])
    dispatch, bus, metrics = _dispatch_stack(
        sender=sender,
        consent=_consent(contract.id),
        fields=[_field(contract.id, FieldName.EMAIL, "ada@example.com")],
        contract=contract,
        notification=notification,
    )
    updated = await dispatch.execute(tenant_id=TENANT.value, notification_id=notification.id)

    assert updated.status is NotificationStatus.FAILED
    assert bus.events[0][0] == "notification.failed"
    assert bus.events[0][2]["reason"] == "smtp down"
    assert metrics.notifications == [("email", "failed")]


@pytest.mark.asyncio
async def test_dispatch_without_consent_skips_without_sending() -> None:
    contract = _contract()
    notification = _notification(contract.id)
    sender = FakeSender([SendResult(ok=True)])
    dispatch, bus, _metrics = _dispatch_stack(
        sender=sender,
        consent=None,
        fields=[_field(contract.id, FieldName.EMAIL, "ada@example.com")],
        contract=contract,
        notification=notification,
    )
    updated = await dispatch.execute(tenant_id=TENANT.value, notification_id=notification.id)

    assert updated.status is NotificationStatus.SKIPPED
    assert sender.calls == []
    assert bus.events[0][2]["reason"] == "consent_missing"


@pytest.mark.asyncio
async def test_dispatch_without_recipient_skips() -> None:
    contract = _contract()
    notification = _notification(contract.id)
    sender = FakeSender([SendResult(ok=True)])
    dispatch, _bus, _metrics = _dispatch_stack(
        sender=sender,
        consent=_consent(contract.id),
        fields=[],
        contract=contract,
        notification=notification,
    )
    updated = await dispatch.execute(tenant_id=TENANT.value, notification_id=notification.id)
    assert updated.status is NotificationStatus.SKIPPED
    assert sender.calls == []


@pytest.mark.asyncio
async def test_dispatch_already_sent_is_idempotent() -> None:
    contract = _contract()
    notification = replace(_notification(contract.id), status=NotificationStatus.SENT, sent_at=NOW)
    sender = FakeSender([SendResult(ok=True)])
    dispatch, _bus, _metrics = _dispatch_stack(
        sender=sender,
        consent=_consent(contract.id),
        fields=[_field(contract.id, FieldName.EMAIL, "ada@example.com")],
        contract=contract,
        notification=notification,
    )
    updated = await dispatch.execute(tenant_id=TENANT.value, notification_id=notification.id)
    assert updated.status is NotificationStatus.SENT
    assert sender.calls == []


# --- Adapter-level retry / breaker behavior ---------------------------------


class FakeSMTP:
    instances: list["FakeSMTP"] = []
    failures_before_success = 0

    def __init__(self, host: str, port: int, timeout: float = 10) -> None:
        self.send_calls = 0
        FakeSMTP.instances.append(self)

    def __enter__(self) -> "FakeSMTP":
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def starttls(self) -> None:
        return None

    def login(self, username: str, password: str) -> None:
        return None

    def send_message(self, message: object) -> None:
        self.send_calls += 1
        if FakeSMTP.failures_before_success > 0:
            FakeSMTP.failures_before_success -= 1
            raise OSError("smtp boom")


def test_smtp_channel_retries_then_succeeds() -> None:
    FakeSMTP.instances = []
    FakeSMTP.failures_before_success = 2
    sleeps: list[float] = []
    channel = SmtpEmailChannel(
        host="localhost",
        port=2525,
        from_address="noreply@example.com",
        sleep_fn=sleeps.append,
        smtp_factory=FakeSMTP,
    )
    result = channel.send(recipient="ada@example.com", subject="S", body="B")
    assert result.ok is True
    assert sum(i.send_calls for i in FakeSMTP.instances) == 3
    assert len(sleeps) == 2


def test_smtp_channel_breaker_opens_after_failures() -> None:
    FakeSMTP.instances = []
    FakeSMTP.failures_before_success = 100
    channel = SmtpEmailChannel(
        host="localhost",
        port=2525,
        from_address="noreply@example.com",
        breaker_fail_max=2,
        sleep_fn=lambda _delay: None,
        smtp_factory=FakeSMTP,
    )
    first = channel.send(recipient="ada@example.com", subject="S", body="B")
    second = channel.send(recipient="ada@example.com", subject="S", body="B")
    assert first.ok is False and second.ok is False
    attempts_after_two = sum(i.send_calls for i in FakeSMTP.instances)
    third = channel.send(recipient="ada@example.com", subject="S", body="B")
    assert third.ok is False
    assert third.error == "circuit_open"
    assert sum(i.send_calls for i in FakeSMTP.instances) == attempts_after_two


def test_textbee_channel_retries_on_500_via_mock_transport() -> None:
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] < 3:
            return httpx.Response(500, json={"error": "boom"})
        return httpx.Response(200, json={"status": "queued"})

    sleeps: list[float] = []
    channel = TextbeeSmsChannel(
        base_url="http://textbee.test",
        sleep_fn=sleeps.append,
        transport=httpx.MockTransport(handler),
    )
    result = channel.send(recipient="+15551234567", subject="", body="Reminder")
    assert result.ok is True
    assert calls["count"] == 3
    assert len(sleeps) == 2
