"""Extraction HTTP integration: upload sample PDF -> run -> list -> review."""

import hashlib
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from backend.infrastructure.drivers.pdf_storage_local import LocalPdfStorage
from backend.infrastructure.repositories.sqlalchemy_audit import (
    AuditLogModel,
    SqlAlchemyAuditRepository,
)
from backend.infrastructure.repositories.sqlalchemy_consent import SqlAlchemyConsentRepository
from backend.infrastructure.repositories.sqlalchemy_contract import SqlAlchemyContractRepository
from backend.infrastructure.repositories.sqlalchemy_field import SqlAlchemyFieldRepository
from backend.interfaces.deps import (
    get_audit_repository,
    get_consent_repository,
    get_contract_repository,
    get_event_bus,
    get_field_repository,
    get_pdf_storage,
)
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

TENANT_A = "11111111-1111-1111-1111-111111111111"
TENANT_B = "22222222-2222-2222-2222-222222222222"
PASSWORD = "Str0ng!Passw0rd"
SAMPLE_PDF = Path(__file__).resolve().parents[3] / "sample_contracts" / "sample-contract.pdf"


@pytest.fixture(autouse=True)
def _encryption_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())


class FakeEventBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict[str, Any]]] = []

    def publish(self, topic: str, key: str, payload: dict[str, Any]) -> None:
        self.events.append((topic, key, payload))


@pytest.fixture
def extraction_client(
    auth_app: FastAPI,
    session_factory: Callable[[], Session],
    tmp_path: Path,
) -> Iterator[tuple[TestClient, FakeEventBus]]:
    bus = FakeEventBus()
    auth_app.dependency_overrides[get_event_bus] = lambda: bus
    auth_app.dependency_overrides[get_pdf_storage] = lambda: LocalPdfStorage(str(tmp_path))
    auth_app.dependency_overrides[get_contract_repository] = lambda: (
        SqlAlchemyContractRepository(session_factory)
    )
    auth_app.dependency_overrides[get_consent_repository] = lambda: SqlAlchemyConsentRepository(
        session_factory
    )
    auth_app.dependency_overrides[get_field_repository] = lambda: SqlAlchemyFieldRepository(
        session_factory
    )
    auth_app.dependency_overrides[get_audit_repository] = lambda: SqlAlchemyAuditRepository(
        session_factory
    )
    with TestClient(auth_app) as client:
        yield client, bus


def _auth_headers(client: TestClient, *, tenant: str = TENANT_A, email: str) -> dict[str, str]:
    register = client.post(
        "/api/v1/auth/register",
        json={"tenant_id": tenant, "email": email, "password": PASSWORD},
    )
    assert register.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"tenant_id": tenant, "email": email, "password": PASSWORD},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _upload_sample(client: TestClient, headers: dict[str, str]) -> Any:
    content = SAMPLE_PDF.read_bytes()
    return client.post(
        "/api/v1/contracts/upload",
        files={"file": ("sample-contract.pdf", content, "application/pdf")},
        headers=headers,
    )


def test_run_extraction_then_list_fields_with_review_flag(
    extraction_client: tuple[TestClient, FakeEventBus],
) -> None:
    client, bus = extraction_client
    headers = _auth_headers(client, email="ada@example.com")
    uploaded = _upload_sample(client, headers)
    assert uploaded.status_code == 201
    contract_id = uploaded.json()["id"]
    assert uploaded.json()["pdf_sha256"] == hashlib.sha256(SAMPLE_PDF.read_bytes()).hexdigest()

    run = client.post("/api/v1/extraction/run", json={"contract_id": contract_id}, headers=headers)
    assert run.status_code == 200
    summary = run.json()
    assert summary["fields_extracted"] >= 4
    assert summary["needs_review_count"] >= 1

    listing = client.get(f"/api/v1/extraction/fields?contract_id={contract_id}", headers=headers)
    assert listing.status_code == 200
    fields = listing.json()
    by_name = {field["field_name"]: field for field in fields}
    assert by_name["email"]["value"] == "ada@example.com"
    assert by_name["email"]["needs_review"] is False
    assert by_name["address"]["needs_review"] is True
    assert by_name["start_date"]["value"] == "2026-01-01"

    topics = [topic for topic, _key, _payload in bus.events]
    assert "contract.ingested" in topics
    assert "fields.extracted" in topics
    assert "field.needs_review" in topics

    # Idempotent rerun: same field count, no duplicates.
    rerun = client.post(
        "/api/v1/extraction/run", json={"contract_id": contract_id}, headers=headers
    )
    assert rerun.json()["fields_extracted"] == summary["fields_extracted"]
    relisted = client.get(f"/api/v1/extraction/fields?contract_id={contract_id}", headers=headers)
    assert len(relisted.json()) == len(fields)


def test_patch_field_conflict_then_success_writes_audit(
    extraction_client: tuple[TestClient, FakeEventBus],
    session_factory: Callable[[], Session],
) -> None:
    client, _bus = extraction_client
    headers = _auth_headers(client, email="ada@example.com")
    contract_id = _upload_sample(client, headers).json()["id"]
    client.post("/api/v1/extraction/run", json={"contract_id": contract_id}, headers=headers)
    fields = client.get(
        f"/api/v1/extraction/fields?contract_id={contract_id}", headers=headers
    ).json()
    address = next(f for f in fields if f["field_name"] == "address")
    field_id = address["id"]

    conflict = client.patch(
        f"/api/v1/extraction/fields/{field_id}",
        json={"value": "1 Corrected Road, London", "version": 999},
        headers=headers,
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "CONFLICT"

    patched = client.patch(
        f"/api/v1/extraction/fields/{field_id}",
        json={"value": "1 Corrected Road, London", "version": address["version"]},
        headers=headers,
    )
    assert patched.status_code == 200
    assert patched.json()["value"] == "1 Corrected Road, London"
    assert patched.json()["needs_review"] is False
    assert patched.json()["version"] == address["version"] + 1

    with session_factory() as session:
        audit_count = session.scalar(
            select(func.count())
            .select_from(AuditLogModel)
            .where(AuditLogModel.action == "field.reviewed")
        )
    assert audit_count == 1


def test_fields_wrong_tenant_contract_404(
    extraction_client: tuple[TestClient, FakeEventBus],
) -> None:
    client, _bus = extraction_client
    headers_a = _auth_headers(client, tenant=TENANT_A, email="ada@example.com")
    headers_b = _auth_headers(client, tenant=TENANT_B, email="grace@example.com")
    contract_id = _upload_sample(client, headers_a).json()["id"]

    intruder = client.get(f"/api/v1/extraction/fields?contract_id={contract_id}", headers=headers_b)
    assert intruder.status_code == 404
