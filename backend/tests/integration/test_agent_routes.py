"""Agent routes: decide (operator, fake LLM) persists; list; RBAC; 404/422."""

from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from backend.domain.entities import Contract, CustomerConsent
from backend.domain.value_objects import Channel, ContractStatus, Role, TenantId
from backend.infrastructure.external.llm_adapters import FakeLlmAdapter
from backend.infrastructure.repositories.sqlalchemy_audit import SqlAlchemyAuditRepository
from backend.infrastructure.repositories.sqlalchemy_consent import SqlAlchemyConsentRepository
from backend.infrastructure.repositories.sqlalchemy_contract import SqlAlchemyContractRepository
from backend.infrastructure.repositories.sqlalchemy_decision import SqlAlchemyDecisionRepository
from backend.infrastructure.repositories.sqlalchemy_response import SqlAlchemyResponseRepository
from backend.infrastructure.repositories.sqlalchemy_user import UserModel
from backend.interfaces.deps import (
    get_audit_repository,
    get_consent_repository,
    get_contract_repository,
    get_decision_repository,
    get_event_bus,
    get_llm_adapter,
    get_response_repository,
)
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

TENANT = TenantId(UUID("11111111-1111-1111-1111-111111111111"))
PASSWORD = "Str0ng!Passw0rd"
NOW = datetime(2026, 12, 7, 12, tzinfo=UTC)


class FakeEventBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict[str, Any]]] = []

    def publish(self, topic: str, key: str, payload: dict[str, Any]) -> None:
        self.events.append((topic, key, payload))


@pytest.fixture
def agent_client(
    auth_app: FastAPI,
    session_factory: Callable[[], Session],
) -> Iterator[tuple[TestClient, FakeEventBus]]:
    bus = FakeEventBus()
    auth_app.dependency_overrides[get_contract_repository] = lambda: (
        SqlAlchemyContractRepository(session_factory)
    )
    auth_app.dependency_overrides[get_consent_repository] = lambda: SqlAlchemyConsentRepository(
        session_factory
    )
    auth_app.dependency_overrides[get_response_repository] = lambda: (
        SqlAlchemyResponseRepository(session_factory)
    )
    auth_app.dependency_overrides[get_decision_repository] = lambda: (
        SqlAlchemyDecisionRepository(session_factory)
    )
    auth_app.dependency_overrides[get_audit_repository] = lambda: SqlAlchemyAuditRepository(
        session_factory
    )
    auth_app.dependency_overrides[get_event_bus] = lambda: bus
    auth_app.dependency_overrides[get_llm_adapter] = lambda: FakeLlmAdapter()
    with TestClient(auth_app) as client:
        yield client, bus


def _seed_contract(session_factory: Callable[[], Session]) -> Contract:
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
        status=ContractStatus.SCHEDULED,
        pdf_sha256="b" * 64,
        pdf_path="./x.pdf",
        start_date=None,
        end_date=date(2027, 1, 6),
        version=2,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyContractRepository(session_factory).create(contract)
    SqlAlchemyConsentRepository(session_factory).create(
        CustomerConsent(
            id=uuid4(),
            contract_id=contract.id,
            channel=Channel.EMAIL,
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


def test_decide_persists_and_lists(
    agent_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, bus = agent_client
    contract = _seed_contract(session_factory)
    headers = _login_as(client, session_factory, "op@example.com", role="operator")

    response = client.post(
        "/api/v1/agent/decide",
        json={"contract_id": str(contract.id), "template": "T-14"},
        headers=headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["chosen_channel"] == "email"
    assert body["outcome"] == "llm"
    assert body["prompt_version"] == "channel-v1"
    assert body["llm_model"] == "fake"

    stored = SqlAlchemyDecisionRepository(session_factory).list_by_contract(contract.id)
    assert len(stored) == 1
    assert str(stored[0].id) == body["id"]
    assert any(t == "agent.decision" for t, _k, _p in bus.events)

    listing = client.get("/api/v1/agent/decisions", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["items"][0]["id"] == body["id"]


def test_decide_unknown_contract_404_and_bad_template_422(
    agent_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _bus = agent_client
    headers = _login_as(client, session_factory, "op@example.com", role="operator")

    missing = client.post(
        "/api/v1/agent/decide", json={"contract_id": str(uuid4())}, headers=headers
    )
    assert missing.status_code == 404

    bad = client.post(
        "/api/v1/agent/decide",
        json={"contract_id": str(uuid4()), "template": "T-99"},
        headers=headers,
    )
    assert bad.status_code == 422


def test_decide_viewer_forbidden(
    agent_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _bus = agent_client
    contract = _seed_contract(session_factory)
    headers = _login_as(client, session_factory, "viewer@example.com", role=None)

    response = client.post(
        "/api/v1/agent/decide",
        json={"contract_id": str(contract.id)},
        headers=headers,
    )
    assert response.status_code == 403
