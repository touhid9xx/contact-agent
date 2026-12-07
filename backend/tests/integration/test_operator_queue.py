"""Operator queue integration: claim CAS, approve gate, reject, RBAC, audit."""

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from backend.domain.entities import Contract, ExtractedField
from backend.domain.value_objects import (
    ContractStatus,
    ExtractionMethod,
    FieldName,
    TenantId,
)
from backend.infrastructure.repositories.sqlalchemy_audit import (
    AuditLogModel,
    SqlAlchemyAuditRepository,
)
from backend.infrastructure.repositories.sqlalchemy_contract import SqlAlchemyContractRepository
from backend.infrastructure.repositories.sqlalchemy_field import SqlAlchemyFieldRepository
from backend.infrastructure.repositories.sqlalchemy_user import UserModel
from backend.interfaces.deps import (
    get_audit_repository,
    get_contract_repository,
    get_event_bus,
    get_field_repository,
)
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

TENANT_A = TenantId(UUID("11111111-1111-1111-1111-111111111111"))
TENANT_B = TenantId(UUID("22222222-2222-2222-2222-222222222222"))
PASSWORD = "Str0ng!Passw0rd"
NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _encryption_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())


class FakeEventBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict[str, Any]]] = []

    def publish(self, topic: str, key: str, payload: dict[str, Any]) -> None:
        self.events.append((topic, key, payload))


@pytest.fixture
def operator_client(
    auth_app: FastAPI,
    session_factory: Callable[[], Session],
) -> Iterator[tuple[TestClient, FakeEventBus]]:
    bus = FakeEventBus()
    auth_app.dependency_overrides[get_event_bus] = lambda: bus
    auth_app.dependency_overrides[get_contract_repository] = lambda: (
        SqlAlchemyContractRepository(session_factory)
    )
    auth_app.dependency_overrides[get_field_repository] = lambda: SqlAlchemyFieldRepository(
        session_factory
    )
    auth_app.dependency_overrides[get_audit_repository] = lambda: SqlAlchemyAuditRepository(
        session_factory
    )
    with TestClient(auth_app) as client:
        yield client, bus


def _headers(
    client: TestClient,
    session_factory: Callable[[], Session],
    *,
    tenant: TenantId,
    email: str,
    role: str | None = None,
) -> tuple[dict[str, str], UUID]:
    registered = client.post(
        "/api/v1/auth/register",
        json={"tenant_id": str(tenant.value), "email": email, "password": PASSWORD},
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
        json={"tenant_id": str(tenant.value), "email": email, "password": PASSWORD},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, user_id


def _seed_contract(
    session_factory: Callable[[], Session],
    *,
    tenant: TenantId,
    uploaded_by: UUID,
    status: ContractStatus,
    address_needs_review: bool,
    sha: str,
) -> Contract:
    contract = Contract(
        id=uuid4(),
        tenant_id=tenant,
        uploaded_by=uploaded_by,
        status=status,
        pdf_sha256=sha,
        pdf_path=f"./data/raw/{sha}.pdf",
        start_date=None,
        end_date=None,
        version=1,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyContractRepository(session_factory).create(contract)
    field_repo = SqlAlchemyFieldRepository(session_factory)
    field_repo.create(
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
    field_repo.create(
        ExtractedField(
            id=uuid4(),
            contract_id=contract.id,
            field_name=FieldName.ADDRESS,
            value="12 Analytical Engine Way, London",
            confidence=0.65,
            method=ExtractionMethod.REGEX,
            source_span="12 Analytical Engine Way, London",
            needs_review=address_needs_review,
            version=1,
            created_at=NOW,
        )
    )
    return contract


def _audit_count(session_factory: Callable[[], Session], action: str) -> int:
    with session_factory() as session:
        total = session.scalar(
            select(func.count()).select_from(AuditLogModel).where(AuditLogModel.action == action)
        )
    return int(total or 0)


def test_queue_lists_only_needs_review_for_tenant(
    operator_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _bus = operator_client
    headers, user_id = _headers(
        client, session_factory, tenant=TENANT_A, email="op@example.com", role="operator"
    )
    queued = _seed_contract(
        session_factory,
        tenant=TENANT_A,
        uploaded_by=user_id,
        status=ContractStatus.NEEDS_REVIEW,
        address_needs_review=True,
        sha="a" * 64,
    )
    _seed_contract(
        session_factory,
        tenant=TENANT_A,
        uploaded_by=user_id,
        status=ContractStatus.SCHEDULED,
        address_needs_review=False,
        sha="b" * 64,
    )

    response = client.get("/api/v1/operator/queue", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["id"] == str(queued.id)


def test_claim_bumps_version_and_stale_claim_conflicts(
    operator_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _bus = operator_client
    headers, user_id = _headers(
        client, session_factory, tenant=TENANT_A, email="op@example.com", role="operator"
    )
    contract = _seed_contract(
        session_factory,
        tenant=TENANT_A,
        uploaded_by=user_id,
        status=ContractStatus.NEEDS_REVIEW,
        address_needs_review=True,
        sha="c" * 64,
    )

    claimed = client.post(
        "/api/v1/operator/queue/claim",
        json={"contract_id": str(contract.id), "version": 1},
        headers=headers,
    )
    assert claimed.status_code == 200
    assert claimed.json()["version"] == 2

    stale = client.post(
        "/api/v1/operator/queue/claim",
        json={"contract_id": str(contract.id), "version": 1},
        headers=headers,
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "CONFLICT"
    assert _audit_count(session_factory, "contract.claimed") == 1


def test_approve_blocked_while_fields_need_review(
    operator_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _bus = operator_client
    headers, user_id = _headers(
        client, session_factory, tenant=TENANT_A, email="op@example.com", role="operator"
    )
    contract = _seed_contract(
        session_factory,
        tenant=TENANT_A,
        uploaded_by=user_id,
        status=ContractStatus.NEEDS_REVIEW,
        address_needs_review=True,
        sha="d" * 64,
    )
    response = client.patch(
        f"/api/v1/operator/contracts/{contract.id}/approve",
        json={"version": 1},
        headers=headers,
    )
    assert response.status_code == 422
    assert "still need review" in response.json()["error"]["message"]


def test_approve_moves_to_scheduled_writes_audit_and_event(
    operator_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, bus = operator_client
    headers, user_id = _headers(
        client, session_factory, tenant=TENANT_A, email="op@example.com", role="operator"
    )
    contract = _seed_contract(
        session_factory,
        tenant=TENANT_A,
        uploaded_by=user_id,
        status=ContractStatus.NEEDS_REVIEW,
        address_needs_review=False,
        sha="e" * 64,
    )
    response = client.patch(
        f"/api/v1/operator/contracts/{contract.id}/approve",
        json={"version": 1},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "scheduled"
    assert _audit_count(session_factory, "contract.approved") == 1
    reviewed = [p for t, _k, p in bus.events if t == "operator.reviewed"]
    assert reviewed and reviewed[0]["decision"] == "approved"


def test_reject_flags_all_fields_and_stays_needs_review(
    operator_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, bus = operator_client
    headers, user_id = _headers(
        client, session_factory, tenant=TENANT_A, email="op@example.com", role="operator"
    )
    contract = _seed_contract(
        session_factory,
        tenant=TENANT_A,
        uploaded_by=user_id,
        status=ContractStatus.NEEDS_REVIEW,
        address_needs_review=False,
        sha="f" * 64,
    )
    response = client.patch(
        f"/api/v1/operator/contracts/{contract.id}/reject",
        json={"version": 1, "reason": "bad scan"},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "needs_review"

    detail = client.get(f"/api/v1/operator/contracts/{contract.id}", headers=headers)
    assert detail.status_code == 200
    assert all(field["needs_review"] for field in detail.json()["fields"])
    assert _audit_count(session_factory, "contract.rejected") == 1
    reviewed = [p for t, _k, p in bus.events if t == "operator.reviewed"]
    assert reviewed and reviewed[0]["decision"] == "rejected"


def test_approve_wrong_state_conflicts(
    operator_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _bus = operator_client
    headers, user_id = _headers(
        client, session_factory, tenant=TENANT_A, email="op@example.com", role="operator"
    )
    contract = _seed_contract(
        session_factory,
        tenant=TENANT_A,
        uploaded_by=user_id,
        status=ContractStatus.SCHEDULED,
        address_needs_review=False,
        sha="0" * 64,
    )
    response = client.patch(
        f"/api/v1/operator/contracts/{contract.id}/approve",
        json={"version": 1},
        headers=headers,
    )
    assert response.status_code == 409


def test_audit_endpoint_lists_contract_actions(
    operator_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _bus = operator_client
    headers, user_id = _headers(
        client, session_factory, tenant=TENANT_A, email="op@example.com", role="operator"
    )
    contract = _seed_contract(
        session_factory,
        tenant=TENANT_A,
        uploaded_by=user_id,
        status=ContractStatus.NEEDS_REVIEW,
        address_needs_review=False,
        sha="2" * 64,
    )
    claim = client.post(
        "/api/v1/operator/queue/claim",
        json={"contract_id": str(contract.id), "version": 1},
        headers=headers,
    )
    assert claim.status_code == 200
    approved = client.patch(
        f"/api/v1/operator/contracts/{contract.id}/approve",
        json={"version": claim.json()["version"]},
        headers=headers,
    )
    assert approved.status_code == 200

    audit = client.get(f"/api/v1/operator/contracts/{contract.id}/audit", headers=headers)
    assert audit.status_code == 200
    actions = [entry["action"] for entry in audit.json()]
    assert actions == ["contract.claimed", "contract.approved"]
    assert audit.json()[0]["actor"] == "op@example.com"


def test_viewer_forbidden_from_queue(
    operator_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _bus = operator_client
    headers, _user_id = _headers(client, session_factory, tenant=TENANT_A, email="view@example.com")
    response = client.get("/api/v1/operator/queue", headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "POLICY_VIOLATION"


def test_operator_detail_wrong_tenant_404(
    operator_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _bus = operator_client
    headers_a, user_a = _headers(
        client, session_factory, tenant=TENANT_A, email="op-a@example.com", role="operator"
    )
    headers_b, _user_b = _headers(
        client, session_factory, tenant=TENANT_B, email="op-b@example.com", role="operator"
    )
    contract = _seed_contract(
        session_factory,
        tenant=TENANT_A,
        uploaded_by=user_a,
        status=ContractStatus.NEEDS_REVIEW,
        address_needs_review=True,
        sha="1" * 64,
    )
    intruder = client.get(f"/api/v1/operator/contracts/{contract.id}", headers=headers_b)
    assert intruder.status_code == 404
    own = client.get(f"/api/v1/operator/contracts/{contract.id}", headers=headers_a)
    assert own.status_code == 200
    assert own.json()["contract"]["id"] == str(contract.id)
    assert len(own.json()["fields"]) == 2
