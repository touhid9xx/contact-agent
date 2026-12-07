"""Optimistic locking: stale-version saves conflict instead of clobbering.

In-memory SQLite only (no network/server) — placed under unit/ per §11 B3;
the mechanism under test is the repository version check + version_id_col.
"""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from backend.domain.entities import Contract, ExtractedField, User
from backend.domain.exceptions import ConflictError
from backend.domain.value_objects import (
    ContractStatus,
    ExtractionMethod,
    FieldName,
    Role,
    TenantId,
)
from backend.infrastructure.repositories.sqlalchemy_contract import SqlAlchemyContractRepository
from backend.infrastructure.repositories.sqlalchemy_field import SqlAlchemyFieldRepository
from backend.infrastructure.repositories.sqlalchemy_user import SqlAlchemyUserRepository
from cryptography.fernet import Fernet
from sqlalchemy.orm import Session

TENANT = TenantId(uuid4())
NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _encryption_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())


def _setup_contract(session_factory: Callable[[], Session]) -> Contract:
    user_repo = SqlAlchemyUserRepository(session_factory)
    owner = User(
        id=uuid4(),
        tenant_id=TENANT,
        email="owner@example.com",
        hashed_password="unused",
        role=Role.OPERATOR,
        is_active=True,
        created_at=NOW,
    )
    user_repo.create(owner)
    repo = SqlAlchemyContractRepository(session_factory)
    contract = Contract(
        id=uuid4(),
        tenant_id=TENANT,
        uploaded_by=owner.id,
        status=ContractStatus.UPLOADED,
        pdf_sha256="c" * 64,
        pdf_path="./data/raw/c.pdf",
        start_date=date(2025, 1, 1),
        end_date=date(2027, 1, 1),
        version=1,
        created_at=NOW,
        updated_at=NOW,
    )
    repo.create(contract)
    return contract


def test_contract_stale_update_conflict(session_factory: Callable[[], Session]) -> None:
    repo = SqlAlchemyContractRepository(session_factory)
    contract = _setup_contract(session_factory)

    first_read = repo.get_by_id(TENANT, contract.id)
    second_read = repo.get_by_id(TENANT, contract.id)
    assert first_read is not None and second_read is not None

    updated = repo.update(replace(first_read, status=ContractStatus.SCHEDULED))
    assert updated.version == 2

    with pytest.raises(ConflictError):
        repo.update(replace(second_read, status=ContractStatus.NOTIFIED))


def test_field_stale_update_conflict(session_factory: Callable[[], Session]) -> None:
    contract = _setup_contract(session_factory)
    field_repo = SqlAlchemyFieldRepository(session_factory)
    field = ExtractedField(
        id=uuid4(),
        contract_id=contract.id,
        field_name=FieldName.EMAIL,
        value="old@example.com",
        confidence=0.5,
        method=ExtractionMethod.REGEX,
        source_span="page 1",
        needs_review=True,
        version=1,
        created_at=NOW,
    )
    field_repo.create(field)

    first_read = field_repo.get_by_id(field.id)
    second_read = field_repo.get_by_id(field.id)
    assert first_read is not None and second_read is not None

    updated = field_repo.update(replace(first_read, value="new@example.com", needs_review=False))
    assert updated.version == 2

    with pytest.raises(ConflictError):
        field_repo.update(replace(second_read, value="stale@example.com"))
