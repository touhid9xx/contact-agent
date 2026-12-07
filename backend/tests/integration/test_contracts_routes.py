"""Contract upload/ingest/list HTTP integration (SQLite + tmp storage + fake bus)."""

import hashlib
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from backend.infrastructure.drivers.pdf_storage_local import LocalPdfStorage
from backend.infrastructure.external.virus_scan_stub import StubVirusScanner
from backend.infrastructure.repositories.sqlalchemy_consent import SqlAlchemyConsentRepository
from backend.infrastructure.repositories.sqlalchemy_contract import SqlAlchemyContractRepository
from backend.interfaces.deps import (
    get_consent_repository,
    get_contract_repository,
    get_event_bus,
    get_pdf_storage,
    get_virus_scanner,
)
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

TENANT_A = "11111111-1111-1111-1111-111111111111"
TENANT_B = "22222222-2222-2222-2222-222222222222"
PASSWORD = "Str0ng!Passw0rd"
PDF_ONE = b"%PDF-1.4 contract-one"
PDF_TWO = b"%PDF-1.4 contract-two"


class FakeEventBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict[str, Any]]] = []

    def publish(self, topic: str, key: str, payload: dict[str, Any]) -> None:
        self.events.append((topic, key, payload))


@pytest.fixture
def contract_client(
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


def _upload(
    client: TestClient, headers: dict[str, str], content: bytes, filename: str = "acme.pdf"
) -> Any:
    return client.post(
        "/api/v1/contracts/upload",
        files={"file": (filename, content, "application/pdf")},
        headers=headers,
    )


def test_upload_pdf_returns_201_and_emits_contract_ingested(
    contract_client: tuple[TestClient, FakeEventBus],
) -> None:
    client, bus = contract_client
    headers = _auth_headers(client, email="ada@example.com")
    response = _upload(client, headers, PDF_ONE)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "uploaded"
    assert body["tenant_id"] == TENANT_A
    assert body["pdf_sha256"] == hashlib.sha256(PDF_ONE).hexdigest()
    assert Path(body["pdf_path"]).exists()

    assert len(bus.events) == 1
    topic, key, payload = bus.events[0]
    assert topic == "contract.ingested"
    assert key == body["id"]
    assert payload["contract_id"] == body["id"]
    assert payload["source"] == "upload"


def test_upload_duplicate_returns_409_with_existing_contract_id(
    contract_client: tuple[TestClient, FakeEventBus],
) -> None:
    client, _bus = contract_client
    headers = _auth_headers(client, email="ada@example.com")
    first = _upload(client, headers, PDF_ONE)
    assert first.status_code == 201
    existing_id = first.json()["id"]

    duplicate = _upload(client, headers, PDF_ONE)
    assert duplicate.status_code == 409
    error = duplicate.json()["error"]
    assert error["code"] == "CONFLICT"
    assert existing_id in error["message"]


def test_upload_non_pdf_rejected_422(contract_client: tuple[TestClient, FakeEventBus]) -> None:
    client, _bus = contract_client
    headers = _auth_headers(client, email="ada@example.com")
    response = _upload(client, headers, b"definitely not a pdf", filename="fake.pdf")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_upload_oversize_rejected_422(contract_client: tuple[TestClient, FakeEventBus]) -> None:
    client, _bus = contract_client
    headers = _auth_headers(client, email="ada@example.com")
    oversize = b"%PDF-" + b"x" * (10 * 1024 * 1024)
    response = _upload(client, headers, oversize)
    assert response.status_code == 422


def test_upload_requires_auth_401(contract_client: tuple[TestClient, FakeEventBus]) -> None:
    client, _bus = contract_client
    response = client.post(
        "/api/v1/contracts/upload",
        files={"file": ("acme.pdf", PDF_ONE, "application/pdf")},
    )
    assert response.status_code == 401


def test_upload_eicar_rejected_when_scan_enabled(
    contract_client: tuple[TestClient, FakeEventBus],
    auth_app: FastAPI,
) -> None:
    client, _bus = contract_client
    auth_app.dependency_overrides[get_virus_scanner] = lambda: StubVirusScanner(enabled=True)
    headers = _auth_headers(client, email="ada@example.com")
    infected = b"%PDF-1.4 EICAR-STANDARD-ANTIVIRUS-TEST-FILE"
    response = _upload(client, headers, infected)
    assert response.status_code == 422
    assert "virus scan" in response.json()["error"]["message"]


def test_ingest_returns_202_and_duplicate_reference_409(
    contract_client: tuple[TestClient, FakeEventBus],
) -> None:
    client, bus = contract_client
    headers = _auth_headers(client, email="ada@example.com")
    payload = {
        "contract_reference": "EXT-2026-001",
        "start_date": "2026-01-01",
        "end_date": "2027-01-01",
    }
    created = client.post("/api/v1/contracts/ingest", json=payload, headers=headers)
    assert created.status_code == 202
    assert created.json()["status"] == "uploaded"
    assert bus.events[0][2]["source"] == "ingest"

    duplicate = client.post("/api/v1/contracts/ingest", json=payload, headers=headers)
    assert duplicate.status_code == 409
    assert created.json()["id"] in duplicate.json()["error"]["message"]


def test_ingest_end_before_start_422(contract_client: tuple[TestClient, FakeEventBus]) -> None:
    client, _bus = contract_client
    headers = _auth_headers(client, email="ada@example.com")
    response = client.post(
        "/api/v1/contracts/ingest",
        json={
            "contract_reference": "EXT-BAD",
            "start_date": "2027-01-01",
            "end_date": "2026-01-01",
        },
        headers=headers,
    )
    assert response.status_code == 422


def test_list_contracts_pagination_and_status_filter(
    contract_client: tuple[TestClient, FakeEventBus],
) -> None:
    client, _bus = contract_client
    headers = _auth_headers(client, email="ada@example.com")
    assert _upload(client, headers, PDF_ONE).status_code == 201
    assert _upload(client, headers, PDF_TWO).status_code == 201
    ingest = client.post(
        "/api/v1/contracts/ingest", json={"contract_reference": "EXT-LIST"}, headers=headers
    )
    assert ingest.status_code == 202

    listing = client.get("/api/v1/contracts", headers=headers)
    assert listing.status_code == 200
    body = listing.json()
    assert body["total"] == 3
    assert len(body["items"]) == 3

    filtered = client.get("/api/v1/contracts?status=needs_review", headers=headers)
    assert filtered.json()["total"] == 0
    assert filtered.json()["items"] == []

    page = client.get("/api/v1/contracts?limit=2&offset=2", headers=headers)
    assert page.json()["total"] == 3
    assert len(page.json()["items"]) == 1


def test_get_contract_by_id_and_tenant_isolation(
    contract_client: tuple[TestClient, FakeEventBus],
) -> None:
    client, _bus = contract_client
    headers_a = _auth_headers(client, tenant=TENANT_A, email="ada@example.com")
    headers_b = _auth_headers(client, tenant=TENANT_B, email="grace@example.com")
    created = _upload(client, headers_a, PDF_ONE)
    assert created.status_code == 201
    contract_id = created.json()["id"]

    fetched = client.get(f"/api/v1/contracts/{contract_id}", headers=headers_a)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == contract_id

    intruder = client.get(f"/api/v1/contracts/{contract_id}", headers=headers_b)
    assert intruder.status_code == 404
    assert intruder.json()["error"]["code"] == "NOT_FOUND"


def test_delete_soft_hides_from_default_list(
    contract_client: tuple[TestClient, FakeEventBus],
) -> None:
    client, _bus = contract_client
    headers = _auth_headers(client, email="ada@example.com")
    created = _upload(client, headers, PDF_ONE)
    assert created.status_code == 201
    contract_id = created.json()["id"]

    deleted = client.delete(f"/api/v1/contracts/{contract_id}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["status"] == "deleted"

    listing = client.get("/api/v1/contracts", headers=headers)
    assert listing.json()["total"] == 0
    deleted_only = client.get("/api/v1/contracts?status=deleted", headers=headers)
    assert deleted_only.json()["total"] == 1
