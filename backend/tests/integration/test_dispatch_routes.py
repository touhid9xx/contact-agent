"""Notification dispatch/schedule HTTP integration (real repos, fake channel)."""

from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from backend.application.ports import SendResult
from backend.domain.entities import Contract, CustomerConsent, ExtractedField, Notification
from backend.domain.value_objects import (
    Channel,
    ContractStatus,
    ExtractionMethod,
    FieldName,
    NotificationStatus,
    TenantId,
)
from backend.infrastructure.repositories.sqlalchemy_consent import SqlAlchemyConsentRepository
from backend.infrastructure.repositories.sqlalchemy_contract import SqlAlchemyContractRepository
from backend.infrastructure.repositories.sqlalchemy_field import SqlAlchemyFieldRepository
from backend.infrastructure.repositories.sqlalchemy_notification import (
    SqlAlchemyNotificationRepository,
)
from backend.infrastructure.repositories.sqlalchemy_user import UserModel
from backend.interfaces.deps import (
    get_channel_registry,
    get_consent_repository,
    get_contract_repository,
    get_event_bus,
    get_field_repository,
    get_notification_repository,
)
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

TENANT = TenantId(UUID("11111111-1111-1111-1111-111111111111"))
PASSWORD = "Str0ng!Passw0rd"
NOW = datetime(2026, 12, 7, 12, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _encryption_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())


class FakeSender:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str]] = []

    def send(self, *, recipient: str, subject: str, body: str) -> SendResult:
        self.calls.append((recipient, subject, body))
        return SendResult(ok=True)


class FakeRegistry:
    def __init__(self, sender: FakeSender) -> None:
        self._sender = sender

    def get(self, channel: Channel) -> FakeSender:
        return self._sender


class FakeEventBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict[str, Any]]] = []

    def publish(self, topic: str, key: str, payload: dict[str, Any]) -> None:
        self.events.append((topic, key, payload))


@pytest.fixture
def dispatch_client(
    auth_app: FastAPI,
    session_factory: Callable[[], Session],
) -> Iterator[tuple[TestClient, FakeSender, FakeEventBus]]:
    sender = FakeSender()
    bus = FakeEventBus()
    auth_app.dependency_overrides[get_channel_registry] = lambda: FakeRegistry(sender)
    auth_app.dependency_overrides[get_event_bus] = lambda: bus
    auth_app.dependency_overrides[get_contract_repository] = lambda: (
        SqlAlchemyContractRepository(session_factory)
    )
    auth_app.dependency_overrides[get_field_repository] = lambda: SqlAlchemyFieldRepository(
        session_factory
    )
    auth_app.dependency_overrides[get_notification_repository] = lambda: (
        SqlAlchemyNotificationRepository(session_factory)
    )
    auth_app.dependency_overrides[get_consent_repository] = lambda: SqlAlchemyConsentRepository(
        session_factory
    )
    with TestClient(auth_app) as client:
        yield client, sender, bus


def _headers(
    client: TestClient,
    session_factory: Callable[[], Session],
    *,
    email: str,
    role: str | None = None,
) -> tuple[dict[str, str], UUID]:
    registered = client.post(
        "/api/v1/auth/register",
        json={"tenant_id": str(TENANT.value), "email": email, "password": PASSWORD},
    )
    assert registered.status_code == 201
    user_id = UUID(registered.json()["id"])
    if role is not None:
        with session_factory() as session:
            model = session.get(UserModel, user_id)
            assert model is not None
            model.role = role
            session.commit()
    login = client.post(
        "/api/v1/auth/login",
        json={"tenant_id": str(TENANT.value), "email": email, "password": PASSWORD},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, user_id


def _seed(
    session_factory: Callable[[], Session],
    user_id: UUID,
    *,
    end_date: date,
    consent_revoked: bool = False,
    create_notification: bool = True,
) -> tuple[Contract, Notification]:
    contract = Contract(
        id=uuid4(),
        tenant_id=TENANT,
        uploaded_by=user_id,
        status=ContractStatus.SCHEDULED,
        pdf_sha256="a" * 64,
        pdf_path="./x.pdf",
        start_date=date(2026, 1, 1),
        end_date=end_date,
        version=1,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyContractRepository(session_factory).create(contract)
    SqlAlchemyFieldRepository(session_factory).create(
        ExtractedField(
            id=uuid4(),
            contract_id=contract.id,
            field_name=FieldName.EMAIL,
            value="ada@example.com",
            confidence=0.95,
            method=ExtractionMethod.REGEX,
            source_span="ada@example.com",
            needs_review=False,
            version=1,
            created_at=NOW,
        )
    )
    SqlAlchemyConsentRepository(session_factory).create(
        CustomerConsent(
            id=uuid4(),
            contract_id=contract.id,
            channel=Channel.EMAIL,
            granted_at=NOW,
            revoked_at=NOW if consent_revoked else None,
            ip_address="203.0.113.9",
        )
    )
    notification = Notification(
        id=uuid4(),
        contract_id=contract.id,
        template="T-30",
        channel=Channel.EMAIL,
        scheduled_date=date.today(),
        status=NotificationStatus.SCHEDULED,
        sent_at=None,
        version=1,
    )
    if create_notification:
        SqlAlchemyNotificationRepository(session_factory).create(notification)
    return contract, notification


def test_send_returns_202_and_marks_sent(
    dispatch_client: tuple[TestClient, FakeSender, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, sender, bus = dispatch_client
    headers, user_id = _headers(client, session_factory, email="ada@example.com")
    _contract, notification = _seed(
        session_factory, user_id, end_date=date.today() + timedelta(days=30)
    )

    response = client.post(f"/api/v1/notifications/{notification.id}/send", headers=headers)

    assert response.status_code == 202
    assert response.json()["status"] == "sent"
    assert response.json()["sent_at"] is not None
    assert sender.calls and sender.calls[0][0] == "ada@example.com"
    assert "Contract reminder (T-30)" in sender.calls[0][1]
    assert bus.events[0][0] == "notification.sent"


def test_send_without_consent_skips(
    dispatch_client: tuple[TestClient, FakeSender, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, sender, _bus = dispatch_client
    headers, user_id = _headers(client, session_factory, email="ada@example.com")
    _contract, notification = _seed(
        session_factory,
        user_id,
        end_date=date.today() + timedelta(days=30),
        consent_revoked=True,
    )

    response = client.post(f"/api/v1/notifications/{notification.id}/send", headers=headers)

    assert response.status_code == 202
    assert response.json()["status"] == "skipped"
    assert sender.calls == []


def test_schedule_run_creates_t30_once(
    dispatch_client: tuple[TestClient, FakeSender, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _sender, _bus = dispatch_client
    headers, user_id = _headers(client, session_factory, email="op@example.com", role="operator")
    contract, _notification = _seed(
        session_factory,
        user_id,
        end_date=date.today() + timedelta(days=30),
        create_notification=False,
    )

    first = client.post("/api/v1/notifications/schedule/run", headers=headers)
    assert first.status_code == 200
    assert first.json()["created"] >= 1

    second = client.post("/api/v1/notifications/schedule/run", headers=headers)
    assert second.status_code == 200
    assert second.json()["created"] == 0

    listing = client.get(f"/api/v1/notifications?contract_id={contract.id}", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert listing.json()["items"][0]["template"] == "T-30"
    assert listing.json()["items"][0]["status"] == "scheduled"


def test_send_unknown_notification_404(
    dispatch_client: tuple[TestClient, FakeSender, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _sender, _bus = dispatch_client
    headers, _user_id = _headers(client, session_factory, email="ada@example.com")
    response = client.post(f"/api/v1/notifications/{uuid4()}/send", headers=headers)
    assert response.status_code == 404


def test_list_notifications_tenant_wide_with_status_filter(
    dispatch_client: tuple[TestClient, FakeSender, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _sender, _bus = dispatch_client
    headers, user_id = _headers(client, session_factory, email="ada@example.com")
    contract, notification = _seed(
        session_factory, user_id, end_date=date.today() + timedelta(days=30)
    )
    client.post(f"/api/v1/notifications/{notification.id}/send", headers=headers)

    listing = client.get("/api/v1/notifications", headers=headers)
    assert listing.status_code == 200
    body = listing.json()
    assert body["total"] == 1
    assert body["items"][0]["id"] == str(notification.id)
    assert body["items"][0]["contract_id"] == str(contract.id)

    sent_only = client.get("/api/v1/notifications?status=sent", headers=headers)
    assert sent_only.json()["total"] == 1
    failed_only = client.get("/api/v1/notifications?status=failed", headers=headers)
    assert failed_only.json()["total"] == 0


def test_daily_stats_counts_by_status(
    dispatch_client: tuple[TestClient, FakeSender, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _sender, _bus = dispatch_client
    headers, user_id = _headers(client, session_factory, email="op@example.com", role="operator")
    _contract, notification = _seed(
        session_factory, user_id, end_date=date.today() + timedelta(days=30)
    )
    assert (
        client.post(f"/api/v1/notifications/{notification.id}/send", headers=headers).status_code
        == 202
    )

    stats = client.get("/api/v1/notifications/stats/daily?days=7", headers=headers)
    assert stats.status_code == 200
    rows = stats.json()
    assert len(rows) == 7
    today_row = rows[-1]
    assert today_row["date"] == date.today().isoformat()
    assert today_row["sent"] == 1
    assert today_row["failed"] == 0


def test_schedule_run_requires_operator(
    dispatch_client: tuple[TestClient, FakeSender, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _sender, _bus = dispatch_client
    headers, _user_id = _headers(client, session_factory, email="ada@example.com")
    response = client.post("/api/v1/notifications/schedule/run", headers=headers)
    assert response.status_code == 403
