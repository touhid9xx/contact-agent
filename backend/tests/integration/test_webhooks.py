"""Webhook integration: HMAC, replay window, idempotency, STOP, escalation."""

import hashlib
import hmac
import time
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from backend.domain.entities import Contract, CustomerConsent, Notification
from backend.domain.value_objects import (
    Channel,
    ContractStatus,
    NotificationStatus,
    Role,
    TenantId,
)
from backend.infrastructure.repositories.redis_cache import RedisCache
from backend.infrastructure.repositories.sqlalchemy_consent import SqlAlchemyConsentRepository
from backend.infrastructure.repositories.sqlalchemy_contract import SqlAlchemyContractRepository
from backend.infrastructure.repositories.sqlalchemy_notification import (
    SqlAlchemyNotificationRepository,
)
from backend.infrastructure.repositories.sqlalchemy_response import SqlAlchemyResponseRepository
from backend.infrastructure.repositories.sqlalchemy_user import UserModel
from backend.interfaces.deps import (
    get_cache,
    get_consent_repository,
    get_contract_repository,
    get_escalation_repository,
    get_event_bus,
    get_notification_repository,
    get_response_repository,
)
from cryptography.fernet import Fernet
from fakeredis import FakeRedis
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

TENANT = TenantId(UUID("11111111-1111-1111-1111-111111111111"))
PASSWORD = "Str0ng!Passw0rd"
SECRET = "test-webhook-secret"
NOW = datetime(2026, 12, 7, 12, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _encryption_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())


class FakeEventBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict[str, Any]]] = []

    def publish(self, topic: str, key: str, payload: dict[str, Any]) -> None:
        self.events.append((topic, key, payload))


@pytest.fixture
def webhook_client(
    auth_app: FastAPI,
    session_factory: Callable[[], Session],
) -> Iterator[tuple[TestClient, FakeEventBus]]:
    bus = FakeEventBus()
    fake_redis = FakeRedis(decode_responses=True)
    auth_app.dependency_overrides[get_cache] = lambda: RedisCache(fake_redis)
    auth_app.dependency_overrides[get_event_bus] = lambda: bus
    auth_app.dependency_overrides[get_contract_repository] = lambda: (
        SqlAlchemyContractRepository(session_factory)
    )
    auth_app.dependency_overrides[get_consent_repository] = lambda: SqlAlchemyConsentRepository(
        session_factory
    )
    auth_app.dependency_overrides[get_response_repository] = lambda: SqlAlchemyResponseRepository(
        session_factory
    )
    auth_app.dependency_overrides[get_notification_repository] = lambda: (
        SqlAlchemyNotificationRepository(session_factory)
    )
    from backend.infrastructure.repositories.sqlalchemy_escalation import (
        SqlAlchemyEscalationRepository,
    )

    auth_app.dependency_overrides[get_escalation_repository] = lambda: (
        SqlAlchemyEscalationRepository(session_factory)
    )
    with TestClient(auth_app) as client:
        yield client, bus


def _seed_contract(
    session_factory: Callable[[], Session],
    *,
    status: ContractStatus = ContractStatus.NOTIFIED,
    with_sms_consent: bool = True,
) -> Contract:
    user_repo_owner = uuid4()
    with session_factory() as session:
        session.add(
            UserModel(
                id=user_repo_owner,
                tenant_id=TENANT.value,
                email="owner@example.com",
                hashed_password="unused",
                role=Role.OPERATOR.value,
                is_active=True,
                created_at=NOW,
            )
        )
        session.commit()
    contract = Contract(
        id=uuid4(),
        tenant_id=TENANT,
        uploaded_by=user_repo_owner,
        status=status,
        pdf_sha256="a" * 64,
        pdf_path="./x.pdf",
        start_date=None,
        end_date=date(2027, 1, 6),
        version=2,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyContractRepository(session_factory).create(contract)
    if with_sms_consent:
        SqlAlchemyConsentRepository(session_factory).create(
            CustomerConsent(
                id=uuid4(),
                contract_id=contract.id,
                channel=Channel.SMS,
                granted_at=NOW,
                revoked_at=None,
                ip_address="203.0.113.9",
            )
        )
    return contract


def _signed_headers(
    body: bytes, *, secret: str = SECRET, timestamp: int | None = None, idem: str = "msg-1"
) -> dict[str, str]:
    ts = timestamp if timestamp is not None else int(time.time())
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return {
        "X-Signature": signature,
        "X-Timestamp": str(ts),
        "X-Idempotency-Key": idem,
        "Content-Type": "application/json",
    }


def _body(contract_id: UUID, text: str = "YES please renew") -> bytes:
    import json

    return json.dumps(
        {"contract_id": str(contract_id), "from": "+442079460958", "text": text, "message_id": "m1"}
    ).encode()


def test_good_webhook_records_response_and_responds_contract(
    webhook_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, bus = webhook_client
    contract = _seed_contract(session_factory)
    body = _body(contract.id)

    response = client.post(
        "/api/v1/webhooks/textbee/inbound", content=body, headers=_signed_headers(body)
    )

    assert response.status_code == 200
    assert response.json()["status"] == "recorded"
    responses = SqlAlchemyResponseRepository(session_factory).list_by_contract(contract.id)
    assert len(responses) == 1
    assert responses[0].payload["text"] == "YES please renew"
    stored = SqlAlchemyContractRepository(session_factory).get_by_id(TENANT, contract.id)
    assert stored is not None and stored.status is ContractStatus.RESPONDED
    assert bus.events[0][0] == "customer.responded"


def test_bad_hmac_rejected_401(
    webhook_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _bus = webhook_client
    contract = _seed_contract(session_factory)
    body = _body(contract.id)
    response = client.post(
        "/api/v1/webhooks/textbee/inbound",
        content=body,
        headers=_signed_headers(body, secret="wrong-secret"),
    )
    assert response.status_code == 401
    assert SqlAlchemyResponseRepository(session_factory).list_by_contract(contract.id) == []


def test_stale_timestamp_rejected_401(
    webhook_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _bus = webhook_client
    contract = _seed_contract(session_factory)
    body = _body(contract.id)
    stale = int(time.time()) - 3600
    response = client.post(
        "/api/v1/webhooks/textbee/inbound",
        content=body,
        headers=_signed_headers(body, timestamp=stale),
    )
    assert response.status_code == 401


def test_duplicate_idempotency_key_not_reprocessed(
    webhook_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _bus = webhook_client
    contract = _seed_contract(session_factory)
    body = _body(contract.id)
    headers = _signed_headers(body, idem="dup-key-1")

    first = client.post("/api/v1/webhooks/textbee/inbound", content=body, headers=headers)
    second = client.post("/api/v1/webhooks/textbee/inbound", content=body, headers=headers)

    assert first.json()["status"] == "recorded"
    assert second.json()["status"] == "duplicate"
    assert len(SqlAlchemyResponseRepository(session_factory).list_by_contract(contract.id)) == 1


def test_stop_revokes_sms_consent(
    webhook_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _bus = webhook_client
    contract = _seed_contract(session_factory)
    body = _body(contract.id, text="STOP")

    response = client.post(
        "/api/v1/webhooks/textbee/inbound",
        content=body,
        headers=_signed_headers(body, idem="stop-1"),
    )

    assert response.status_code == 200
    consent_repo = SqlAlchemyConsentRepository(session_factory)
    assert consent_repo.get_active(contract.id, Channel.SMS) is None
    assert len(consent_repo.list_by_contract(contract.id)) == 1


def test_unknown_contract_is_unmatched_not_error(
    webhook_client: tuple[TestClient, FakeEventBus],
) -> None:
    client, _bus = webhook_client
    body = _body(uuid4())
    response = client.post(
        "/api/v1/webhooks/textbee/inbound",
        content=body,
        headers=_signed_headers(body, idem="unknown-1"),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "unmatched"


def test_escalation_scan_creates_after_14_day_silence(
    webhook_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, bus = webhook_client
    contract = _seed_contract(session_factory)
    sent_at = datetime.now(UTC) - timedelta(days=20)
    SqlAlchemyNotificationRepository(session_factory).create(
        Notification(
            id=uuid4(),
            contract_id=contract.id,
            template="T-14",
            channel=Channel.EMAIL,
            scheduled_date=sent_at.date(),
            status=NotificationStatus.SENT,
            sent_at=sent_at,
            version=2,
        )
    )
    # Operator token for the scan endpoint.
    registered = client.post(
        "/api/v1/auth/register",
        json={"tenant_id": str(TENANT.value), "email": "op@example.com", "password": PASSWORD},
    )
    user_id = UUID(registered.json()["id"])
    with session_factory() as session:
        model = session.get(UserModel, user_id)
        assert model is not None
        model.role = "operator"
        session.commit()
    login = client.post(
        "/api/v1/auth/login",
        json={"tenant_id": str(TENANT.value), "email": "op@example.com", "password": PASSWORD},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    scan = client.post("/api/v1/escalations/scan", headers=headers)
    assert scan.status_code == 200
    assert scan.json()["created"] == 1

    listing = client.get("/api/v1/escalations", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    escalation_id = listing.json()["items"][0]["id"]

    resolved = client.patch(f"/api/v1/escalations/{escalation_id}/resolve", headers=headers)
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"
    assert resolved.json()["resolved_by"] == str(user_id)
    assert any(t == "escalation.triggered" for t, _k, _p in bus.events)
