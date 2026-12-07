"""GDPR export/erase + retention with fake repositories."""

from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from backend.application.use_cases.gdpr import EraseContract, ExportContractData, RunRetention
from backend.domain.entities import AuditLog, Contract, ExtractedField
from backend.domain.exceptions import ResourceNotFoundError
from backend.domain.value_objects import (
    ContractStatus,
    ExtractionMethod,
    FieldName,
    TenantId,
)

TENANT = TenantId(uuid4())
NOW = datetime(2026, 12, 7, 12, tzinfo=UTC)
TODAY = date(2026, 12, 7)


def _contract(contract_id: UUID, *, created_at: datetime, status: ContractStatus) -> Contract:
    return Contract(
        id=contract_id,
        tenant_id=TENANT,
        uploaded_by=uuid4(),
        status=status,
        pdf_sha256="a" * 64,
        pdf_path="./x.pdf",
        start_date=None,
        end_date=None,
        version=1,
        created_at=created_at,
        updated_at=created_at,
    )


class FakeContracts:
    def __init__(self, contracts: dict[UUID, Contract]) -> None:
        self._contracts = dict(contracts)
        self.deleted: list[UUID] = []

    def get_by_id(self, tenant_id: TenantId, contract_id: UUID) -> Contract | None:
        contract = self._contracts.get(contract_id)
        return contract if contract is not None and contract.tenant_id == tenant_id else None

    def list_by_status(
        self, status: ContractStatus, *, limit: int = 100, offset: int = 0
    ) -> list[Contract]:
        matched = [c for c in self._contracts.values() if c.status is status]
        return matched[offset : offset + limit]

    def delete(self, contract_id: UUID) -> bool:
        self.deleted.append(contract_id)
        return self._contracts.pop(contract_id, None) is not None


class FakeListRepo:
    def __init__(self, items: list[Any]) -> None:
        self._items = items

    def list_by_contract(self, contract_id: UUID) -> list[Any]:
        return [i for i in self._items if getattr(i, "contract_id", None) == contract_id]


class FakeAudit:
    def __init__(self) -> None:
        self.entries: list[Any] = []
        self.purged = 0

    def create(self, entry: Any) -> Any:
        self.entries.append(entry)
        return entry

    def list_by_tenant(
        self, tenant_id: TenantId, *, limit: int = 100, offset: int = 0
    ) -> list[Any]:
        return list(self.entries)

    def list_by_entity(self, entity: str, entity_id: UUID) -> list[Any]:
        return [e for e in self.entries if e.entity == entity and e.entity_id == entity_id]

    def delete_older_than(self, cutoff: datetime, *, dry_run: bool = False) -> int:
        old = [e for e in self.entries if e.timestamp < cutoff]
        if not dry_run:
            self.entries = [e for e in self.entries if e.timestamp >= cutoff]
            self.purged += len(old)
        return len(old)


class FakeNotifications:
    def __init__(self) -> None:
        self.dry_runs: list[bool] = []

    def list_by_contract(self, contract_id: UUID) -> list[Any]:
        return []

    def delete_older_than(self, cutoff: date, *, dry_run: bool = False) -> int:
        self.dry_runs.append(dry_run)
        return 3


def _field(contract_id: UUID) -> ExtractedField:
    return ExtractedField(
        id=uuid4(),
        contract_id=contract_id,
        field_name=FieldName.EMAIL,
        value="ada@example.com",
        confidence=0.9,
        method=ExtractionMethod.REGEX,
        source_span="email",
        needs_review=False,
        version=1,
        created_at=NOW,
    )


def _exporter(contracts: FakeContracts, field: ExtractedField) -> ExportContractData:
    empty = FakeListRepo([])
    return ExportContractData(
        contract_repo=contracts,  # type: ignore[arg-type]
        field_repo=FakeListRepo([field]),  # type: ignore[arg-type]
        consent_repo=empty,  # type: ignore[arg-type]
        notification_repo=empty,  # type: ignore[arg-type]
        response_repo=empty,  # type: ignore[arg-type]
        decision_repo=empty,  # type: ignore[arg-type]
        escalation_repo=empty,  # type: ignore[arg-type]
        voice_repo=empty,  # type: ignore[arg-type]
    )


@pytest.mark.asyncio
async def test_export_bundles_contract_and_children() -> None:
    contract = _contract(uuid4(), created_at=NOW, status=ContractStatus.SCHEDULED)
    exporter = _exporter(FakeContracts({contract.id: contract}), _field(contract.id))

    bundle = await exporter.execute(tenant_id=TENANT.value, contract_id=contract.id)

    assert bundle["contract"]["id"] == str(contract.id)
    assert bundle["fields"][0]["value"] == "ada@example.com"
    assert bundle["notifications"] == []


@pytest.mark.asyncio
async def test_export_unknown_contract_404() -> None:
    contract = _contract(uuid4(), created_at=NOW, status=ContractStatus.SCHEDULED)
    exporter = _exporter(FakeContracts({contract.id: contract}), _field(contract.id))
    with pytest.raises(ResourceNotFoundError):
        await exporter.execute(tenant_id=TENANT.value, contract_id=uuid4())


@pytest.mark.asyncio
async def test_erase_deletes_and_audits() -> None:
    contract = _contract(uuid4(), created_at=NOW, status=ContractStatus.DELETED)
    contracts = FakeContracts({contract.id: contract})
    audit = FakeAudit()
    eraser = EraseContract(contract_repo=contracts, audit_repo=audit)  # type: ignore[arg-type]

    erased = await eraser.execute(
        tenant_id=TENANT.value,
        contract_id=contract.id,
        actor="admin@example.com",
        request_id="req-1",
    )

    assert erased == contract.id
    assert contracts.deleted == [contract.id]
    assert contract.id not in contracts._contracts
    assert len(audit.entries) == 1
    assert audit.entries[0].action == "gdpr.erased"


@pytest.mark.asyncio
async def test_retention_dry_run_counts_and_real_run_deletes() -> None:
    old_deleted = _contract(
        uuid4(), created_at=NOW - timedelta(days=3000), status=ContractStatus.DELETED
    )
    recent_deleted = _contract(
        uuid4(), created_at=NOW - timedelta(days=10), status=ContractStatus.DELETED
    )
    old_expired = _contract(
        uuid4(), created_at=NOW - timedelta(days=3000), status=ContractStatus.EXPIRED
    )
    contracts = FakeContracts({c.id: c for c in (old_deleted, recent_deleted, old_expired)})
    runner = RunRetention(
        contract_repo=contracts,  # type: ignore[arg-type]
        notification_repo=FakeNotifications(),  # type: ignore[arg-type]
        audit_repo=FakeAudit(),
    )

    dry = await runner.execute(
        today=TODAY, contract_days=2555, notification_days=365, audit_days=730, dry_run=True
    )
    assert dry.contracts_purged == 2
    assert dry.notifications_purged == 3
    assert contracts.deleted == []

    real = await runner.execute(
        today=TODAY, contract_days=2555, notification_days=365, audit_days=730, dry_run=False
    )
    assert real.contracts_purged == 2
    assert set(contracts.deleted) == {old_deleted.id, old_expired.id}
    assert set(contracts._contracts) == {recent_deleted.id}


@pytest.mark.asyncio
async def test_audit_retention_cutoff() -> None:
    audit = FakeAudit()
    old_entry = AuditLog(
        id=uuid4(),
        tenant_id=TENANT,
        actor="op@example.com",
        action="x",
        entity="contract",
        entity_id=uuid4(),
        before=None,
        after=None,
        request_id="r",
        timestamp=NOW - timedelta(days=900),
    )
    audit.create(old_entry)
    runner = RunRetention(
        contract_repo=FakeContracts({}),  # type: ignore[arg-type]
        notification_repo=FakeNotifications(),  # type: ignore[arg-type]
        audit_repo=audit,
    )

    report = await runner.execute(
        today=TODAY, contract_days=2555, notification_days=365, audit_days=730, dry_run=False
    )

    assert report.audit_purged == 1
    assert audit.entries == []
