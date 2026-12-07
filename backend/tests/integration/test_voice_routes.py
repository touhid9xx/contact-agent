"""Voice routes: TCPA-guarded call placement + list; RBAC; compliance errors."""

from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from backend.application.use_cases.place_voice_call import PlaceVoiceCall
from backend.domain.entities import Contract, CustomerConsent, ExtractedField
from backend.domain.value_objects import (
    Channel,
    ContractStatus,
    ExtractionMethod,
    FieldName,
    Role,
    TenantId,
)
from backend.infrastructure.drivers.channel_voice_pyvoip.adapter import (
    PyVoipVoiceChannel,
    StubAmdAdapter,
    StubTtsAdapter,
)
from backend.infrastructure.external.dnc_csv import CsvDncChecker
from backend.infrastructure.external.template_loader import FileTemplateRenderer
from backend.infrastructure.repositories.sqlalchemy_audit import SqlAlchemyAuditRepository
from backend.infrastructure.repositories.sqlalchemy_consent import SqlAlchemyConsentRepository
from backend.infrastructure.repositories.sqlalchemy_contract import SqlAlchemyContractRepository
from backend.infrastructure.repositories.sqlalchemy_field import SqlAlchemyFieldRepository
from backend.infrastructure.repositories.sqlalchemy_user import UserModel
from backend.infrastructure.repositories.sqlalchemy_voice import SqlAlchemyVoiceRepository
from backend.interfaces.deps import (
    get_amd_port,
    get_audit_repository,
    get_consent_repository,
    get_contract_repository,
    get_dnc_checker,
    get_event_bus,
    get_field_repository,
    get_tts_port,
    get_voice_call_port,
    get_voice_caller,
    get_voice_repository,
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


class FakeEventBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict[str, Any]]] = []

    def publish(self, topic: str, key: str, payload: dict[str, Any]) -> None:
        self.events.append((topic, key, payload))


@pytest.fixture
def voice_client(
    auth_app: FastAPI,
    session_factory: Callable[[], Session],
) -> Iterator[tuple[TestClient, FakeEventBus]]:
    bus = FakeEventBus()
    auth_app.dependency_overrides[get_contract_repository] = lambda: (
        SqlAlchemyContractRepository(session_factory)
    )
    auth_app.dependency_overrides[get_field_repository] = lambda: SqlAlchemyFieldRepository(
        session_factory
    )
    auth_app.dependency_overrides[get_consent_repository] = lambda: SqlAlchemyConsentRepository(
        session_factory
    )
    auth_app.dependency_overrides[get_voice_repository] = lambda: SqlAlchemyVoiceRepository(
        session_factory
    )
    auth_app.dependency_overrides[get_audit_repository] = lambda: SqlAlchemyAuditRepository(
        session_factory
    )
    auth_app.dependency_overrides[get_event_bus] = lambda: bus
    auth_app.dependency_overrides[get_amd_port] = lambda: StubAmdAdapter()
    auth_app.dependency_overrides[get_tts_port] = lambda: StubTtsAdapter()
    auth_app.dependency_overrides[get_voice_call_port] = lambda: PyVoipVoiceChannel(mock=True)
    auth_app.dependency_overrides[get_dnc_checker] = lambda: CsvDncChecker(
        "data/dnc-integration-missing.csv"
    )

    def _wide_window_caller() -> PlaceVoiceCall:
        # The route stamps real wall-clock UTC; the happy path must not flake
        # outside 08:00-21:00, so the test wires a 0-24 window (the window
        # logic itself is unit-tested with explicit timestamps).
        from backend.infrastructure.external.prometheus_collectors import PrometheusMetrics

        return PlaceVoiceCall(
            contract_repo=SqlAlchemyContractRepository(session_factory),
            field_repo=SqlAlchemyFieldRepository(session_factory),
            consent_repo=SqlAlchemyConsentRepository(session_factory),
            voice_repo=SqlAlchemyVoiceRepository(session_factory),
            audit_repo=SqlAlchemyAuditRepository(session_factory),
            event_bus=bus,
            template_renderer=FileTemplateRenderer(
                Path(__file__).resolve().parents[2] / "templates" / "en"
            ),
            amd=StubAmdAdapter(),
            tts=StubTtsAdapter(),
            voice_port=PyVoipVoiceChannel(mock=True),
            dnc=CsvDncChecker("data/dnc-integration-missing.csv"),
            metrics=PrometheusMetrics(),
            window_start_hour=0,
            window_end_hour=24,
        )

    auth_app.dependency_overrides[get_voice_caller] = _wide_window_caller
    with TestClient(auth_app) as client:
        yield client, bus


def _seed_contract(
    session_factory: Callable[[], Session],
    *,
    with_voice_consent: bool = True,
) -> Contract:
    owner = uuid4()
    with session_factory() as session:
        session.add(
            UserModel(
                id=owner,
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
        uploaded_by=owner,
        status=ContractStatus.NOTIFIED,
        pdf_sha256="c" * 64,
        pdf_path="./x.pdf",
        start_date=None,
        end_date=date(2026, 12, 21),
        version=2,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyContractRepository(session_factory).create(contract)
    SqlAlchemyFieldRepository(session_factory).create(
        ExtractedField(
            id=uuid4(),
            contract_id=contract.id,
            field_name=FieldName.PHONE,
            value="+442079460958",
            confidence=0.95,
            method=ExtractionMethod.REGEX,
            source_span="phone",
            needs_review=False,
            version=1,
            created_at=NOW,
        )
    )
    if with_voice_consent:
        SqlAlchemyConsentRepository(session_factory).create(
            CustomerConsent(
                id=uuid4(),
                contract_id=contract.id,
                channel=Channel.VOICE,
                granted_at=NOW,
                revoked_at=None,
                ip_address="203.0.113.9",
            )
        )
    return contract


def _login_as(
    client: TestClient,
    session_factory: Callable[[], Session],
    email: str,
    *,
    role: str | None,
) -> dict[str, str]:
    registered = client.post(
        "/api/v1/auth/register",
        json={"tenant_id": str(TENANT.value), "email": email, "password": PASSWORD},
    )
    assert registered.status_code == 201
    if role is not None:
        with session_factory() as session:
            model = session.get(UserModel, UUID(registered.json()["id"]))
            assert model is not None
            model.role = role
            session.commit()
    login = client.post(
        "/api/v1/auth/login",
        json={"tenant_id": str(TENANT.value), "email": email, "password": PASSWORD},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_place_voice_call_and_list(
    voice_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, bus = voice_client
    contract = _seed_contract(session_factory)
    headers = _login_as(client, session_factory, "op@example.com", role="operator")

    response = client.post(
        "/api/v1/voice/call",
        json={"contract_id": str(contract.id), "template": "T-14"},
        headers=headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["amd_result"] == "HUMAN"
    assert body["tts_used"] is True
    assert body["call_id"].startswith("mock-")
    assert body["dnc_checked"] is True
    assert body["consent_checked"] is True

    stored = SqlAlchemyVoiceRepository(session_factory).list_by_contract(contract.id)
    assert len(stored) == 1
    assert any(t == "voice.call_completed" for t, _k, _p in bus.events)

    listing = client.get(f"/api/v1/voice/calls?contract_id={contract.id}", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["items"][0]["id"] == body["id"]


def test_voice_consent_missing_is_compliance_403(
    voice_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _bus = voice_client
    contract = _seed_contract(session_factory, with_voice_consent=False)
    headers = _login_as(client, session_factory, "op@example.com", role="operator")

    response = client.post(
        "/api/v1/voice/call",
        json={"contract_id": str(contract.id)},
        headers=headers,
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "COMPLIANCE_ERROR"
    assert SqlAlchemyVoiceRepository(session_factory).list_by_contract(contract.id) == []


def test_voice_unknown_contract_404_and_viewer_forbidden(
    voice_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _bus = voice_client
    contract = _seed_contract(session_factory)
    op_headers = _login_as(client, session_factory, "op@example.com", role="operator")
    viewer_headers = _login_as(client, session_factory, "viewer@example.com", role=None)

    missing = client.post(
        "/api/v1/voice/call", json={"contract_id": str(uuid4())}, headers=op_headers
    )
    assert missing.status_code == 404

    forbidden = client.post(
        "/api/v1/voice/call",
        json={"contract_id": str(contract.id)},
        headers=viewer_headers,
    )
    assert forbidden.status_code == 403
