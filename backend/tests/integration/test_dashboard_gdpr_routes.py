"""Dashboard KPIs + GDPR export/erase/retention/DNC routes (real repos)."""

from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from backend.domain.entities import Contract, ExtractedField, Notification
from backend.domain.value_objects import (
    Channel,
    ContractStatus,
    ExtractionMethod,
    FieldName,
    NotificationStatus,
    Role,
    TenantId,
)
from backend.infrastructure.external.dnc_csv import CsvDncChecker
from backend.infrastructure.repositories.sqlalchemy_audit import SqlAlchemyAuditRepository
from backend.infrastructure.repositories.sqlalchemy_contract import SqlAlchemyContractRepository
from backend.infrastructure.repositories.sqlalchemy_field import SqlAlchemyFieldRepository
from backend.infrastructure.repositories.sqlalchemy_notification import (
    SqlAlchemyNotificationRepository,
)
from backend.infrastructure.repositories.sqlalchemy_user import UserModel
from backend.interfaces.deps import (
    get_audit_repository,
    get_contract_repository,
    get_dnc_checker,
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


@pytest.fixture
def dash_client(
    auth_app: FastAPI,
    session_factory: Callable[[], Session],
    tmp_path: Path,
) -> Iterator[TestClient]:
    auth_app.dependency_overrides[get_contract_repository] = lambda: (
        SqlAlchemyContractRepository(session_factory)
    )
    auth_app.dependency_overrides[get_field_repository] = lambda: SqlAlchemyFieldRepository(
        session_factory
    )
    auth_app.dependency_overrides[get_notification_repository] = lambda: (
        SqlAlchemyNotificationRepository(session_factory)
    )
    auth_app.dependency_overrides[get_audit_repository] = lambda: SqlAlchemyAuditRepository(
        session_factory
    )
    auth_app.dependency_overrides[get_dnc_checker] = lambda: CsvDncChecker(tmp_path / "dnc.csv")
    with TestClient(auth_app) as client:
        yield client


def _seed(session_factory: Callable[[], Session]) -> Contract:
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
        pdf_sha256="d" * 64,
        pdf_path="./x.pdf",
        start_date=None,
        end_date=date(2027, 1, 6),
        version=2,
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
            confidence=0.5,
            method=ExtractionMethod.REGEX,
            source_span="email",
            needs_review=True,
            version=1,
            created_at=NOW,
        )
    )
    SqlAlchemyNotificationRepository(session_factory).create(
        Notification(
            id=uuid4(),
            contract_id=contract.id,
            template="T-14",
            channel=Channel.EMAIL,
            scheduled_date=NOW.date(),
            status=NotificationStatus.SENT,
            sent_at=NOW,
            version=2,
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


def test_kpis_reflect_seeded_data(
    dash_client: TestClient,
    session_factory: Callable[[], Session],
) -> None:
    _seed(session_factory)
    headers = _login_as(dash_client, session_factory, "op@example.com", role="operator")

    response = dash_client.get("/api/v1/dashboard/kpis", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["contracts_by_status"]["scheduled"] == 1
    assert body["notifications_by_status"]["sent"] == 1
    assert body["notifications_by_channel"]["email"] == 1
    assert body["fields_needs_review"] == 1


def test_gdpr_export_then_erase_lifecycle(
    dash_client: TestClient,
    session_factory: Callable[[], Session],
) -> None:
    contract = _seed(session_factory)
    op_headers = _login_as(dash_client, session_factory, "op@example.com", role="operator")
    admin_headers = _login_as(dash_client, session_factory, "admin@example.com", role="admin")

    export = dash_client.get(f"/api/v1/gdpr/contracts/{contract.id}/export", headers=op_headers)
    assert export.status_code == 200
    bundle = export.json()
    assert bundle["contract"]["id"] == str(contract.id)
    assert bundle["fields"][0]["value"] == "ada@example.com"
    assert bundle["notifications"][0]["status"] == "sent"

    forbidden = dash_client.delete(f"/api/v1/gdpr/contracts/{contract.id}", headers=op_headers)
    assert forbidden.status_code == 403

    erased = dash_client.delete(f"/api/v1/gdpr/contracts/{contract.id}", headers=admin_headers)
    assert erased.status_code == 200
    assert erased.json() == {"contract_id": str(contract.id), "erased": True}

    gone = dash_client.get(f"/api/v1/gdpr/contracts/{contract.id}/export", headers=op_headers)
    assert gone.status_code == 404
    assert SqlAlchemyContractRepository(session_factory).get_by_id(TENANT, contract.id) is None


def test_retention_dry_run_and_dnc_management(
    dash_client: TestClient,
    session_factory: Callable[[], Session],
) -> None:
    _seed(session_factory)
    headers = _login_as(dash_client, session_factory, "admin@example.com", role="admin")

    report = dash_client.post("/api/v1/gdpr/retention/run", json={"dry_run": True}, headers=headers)
    assert report.status_code == 200
    body = report.json()
    assert body["dry_run"] is True
    assert body["contracts_purged"] == 0

    added = dash_client.post(
        "/api/v1/gdpr/dnc", json={"phone": "+44 20 7946 0958"}, headers=headers
    )
    assert added.status_code == 200
    assert added.json()["blocked"] is True

    listing = dash_client.get("/api/v1/gdpr/dnc", headers=headers)
    assert listing.status_code == 200
    assert "2079460958" in listing.json()["items"]
