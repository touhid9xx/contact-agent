"""ExtractFields aggregation/status/metrics with fake ports (§11 B5)."""

from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from backend.application.ports import RawFieldCandidate
from backend.application.use_cases.extract_fields import ExtractFields
from backend.domain.entities import Contract, ExtractedField
from backend.domain.value_objects import (
    ContractStatus,
    ExtractionMethod,
    FieldName,
    TenantId,
)

TENANT = TenantId(uuid4())
NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


class FakeContractRepo:
    def __init__(self, contract: Contract) -> None:
        self._contract = contract
        self.updated: list[Contract] = []

    def create(self, contract: Contract) -> Contract:
        self._contract = contract
        return contract

    def get_by_id(self, tenant_id: TenantId, contract_id: UUID) -> Contract | None:
        if tenant_id != self._contract.tenant_id or contract_id != self._contract.id:
            return None
        return self._contract

    def get_by_hash(self, tenant_id: TenantId, pdf_sha256: str) -> Contract | None:
        if tenant_id == self._contract.tenant_id and pdf_sha256 == self._contract.pdf_sha256:
            return self._contract
        return None

    def get_by_id_any_tenant(self, contract_id: UUID) -> Contract | None:
        return self._contract if contract_id == self._contract.id else None

    def list_by_status(
        self, status: ContractStatus, *, limit: int = 100, offset: int = 0
    ) -> list[Contract]:
        return [self._contract] if self._contract.status is status else []

    def list_by_tenant(
        self,
        tenant_id: TenantId,
        *,
        status: ContractStatus | None = None,
        limit: int = 100,
        offset: int = 0,
        include_deleted: bool = False,
    ) -> list[Contract]:
        return [self._contract] if tenant_id == self._contract.tenant_id else []

    def count_by_tenant(
        self,
        tenant_id: TenantId,
        *,
        status: ContractStatus | None = None,
        include_deleted: bool = False,
    ) -> int:
        return 1 if tenant_id == self._contract.tenant_id else 0

    def update(self, contract: Contract) -> Contract:
        self._contract = replace(contract, version=contract.version + 1)
        self.updated.append(self._contract)
        return self._contract

    def delete(self, contract_id: UUID) -> bool:
        return contract_id == self._contract.id


class FakeFieldRepo:
    def __init__(self) -> None:
        self.created: list[ExtractedField] = []

    def create(self, field: ExtractedField) -> ExtractedField:
        self.created.append(field)
        return field

    def get_by_id(self, field_id: UUID) -> ExtractedField | None:
        return next((f for f in self.created if f.id == field_id), None)

    def list_by_contract(self, contract_id: UUID) -> list[ExtractedField]:
        return [f for f in self.created if f.contract_id == contract_id]

    def update(self, field: ExtractedField) -> ExtractedField:
        self.created = [field if f.id == field.id else f for f in self.created]
        return field

    def count_needs_review_by_tenant(self, tenant_id: TenantId) -> int:
        return sum(1 for f in self.created if f.needs_review)


class FakeEventBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict[str, Any]]] = []

    def publish(self, topic: str, key: str, payload: dict[str, Any]) -> None:
        self.events.append((topic, key, payload))


class FakeExtractor:
    def __init__(self, candidates: list[RawFieldCandidate]) -> None:
        self._candidates = candidates

    def extract(self, *, contract_id: UUID, pdf_path: str) -> list[RawFieldCandidate]:
        return list(self._candidates)


class FakeMetrics:
    def __init__(self) -> None:
        self.confidences: list[float] = []
        self.notifications: list[tuple[str, str]] = []

    def record_extraction(self, confidence: float) -> None:
        self.confidences.append(confidence)

    def record_notification(self, channel: str, status: str) -> None:
        self.notifications.append((channel, status))

    def record_escalation(self) -> None:
        return None

    def record_agent_decision(self, outcome: str) -> None:
        return None

    def record_voice_call(self, amd_result: str) -> None:
        return None


def _contract() -> Contract:
    return Contract(
        id=uuid4(),
        tenant_id=TENANT,
        uploaded_by=uuid4(),
        status=ContractStatus.UPLOADED,
        pdf_sha256="a" * 64,
        pdf_path="./data/raw/x.pdf",
        start_date=None,
        end_date=None,
        version=1,
        created_at=NOW,
        updated_at=NOW,
    )


def _stack(
    candidates: list[RawFieldCandidate],
) -> tuple[ExtractFields, FakeContractRepo, FakeFieldRepo, FakeEventBus, FakeMetrics, Contract]:
    contract = _contract()
    contract_repo = FakeContractRepo(contract)
    field_repo = FakeFieldRepo()
    bus = FakeEventBus()
    metrics = FakeMetrics()
    use_case = ExtractFields(
        contract_repo=contract_repo,
        field_repo=field_repo,
        event_bus=bus,
        extractors=[FakeExtractor(candidates)],
        confidence_threshold=0.8,
        metrics=metrics,
    )
    return use_case, contract_repo, field_repo, bus, metrics, contract


def _candidate(field: FieldName, value: str, confidence: float) -> RawFieldCandidate:
    return RawFieldCandidate(
        field_name=field,
        value=value,
        confidence=confidence,
        method=ExtractionMethod.REGEX,
        source_span=value,
    )


@pytest.mark.asyncio
async def test_high_confidence_fields_schedule_contract() -> None:
    use_case, contract_repo, field_repo, bus, metrics, contract = _stack(
        [
            _candidate(FieldName.EMAIL, "ada@example.com", 0.95),
            _candidate(FieldName.START_DATE, "2026-01-01", 0.90),
        ]
    )
    fields = await use_case.execute(tenant_id=TENANT.value, contract_id=contract.id)

    assert len(fields) == 2
    assert all(not field.needs_review for field in fields)
    assert contract_repo.updated[-1].status is ContractStatus.SCHEDULED
    # B7 amendment: extracted dates sync onto the contract row for scheduling.
    assert contract_repo.updated[-1].start_date == date(2026, 1, 1)
    assert metrics.confidences == [0.95, 0.90]
    topics = [topic for topic, _key, _payload in bus.events]
    assert topics == ["fields.extracted"]


@pytest.mark.asyncio
async def test_low_confidence_field_flags_review_and_contract_status() -> None:
    use_case, contract_repo, _field_repo, bus, _metrics, contract = _stack(
        [
            _candidate(FieldName.EMAIL, "ada@example.com", 0.95),
            _candidate(FieldName.ADDRESS, "12 Analytical Engine Way, London", 0.65),
        ]
    )
    fields = await use_case.execute(tenant_id=TENANT.value, contract_id=contract.id)

    address = next(f for f in fields if f.field_name is FieldName.ADDRESS)
    assert address.needs_review is True
    assert contract_repo.updated[-1].status is ContractStatus.NEEDS_REVIEW
    topics = [topic for topic, _key, _payload in bus.events]
    assert topics == ["field.needs_review", "fields.extracted"]
    needs_review_payload = bus.events[0][2]
    assert needs_review_payload["field_id"] == str(address.id)
    assert needs_review_payload["confidence"] == 0.65


@pytest.mark.asyncio
async def test_rerun_is_idempotent_returns_existing_fields() -> None:
    use_case, _contract_repo, field_repo, _bus, _metrics, contract = _stack(
        [_candidate(FieldName.EMAIL, "ada@example.com", 0.95)]
    )
    first = await use_case.execute(tenant_id=TENANT.value, contract_id=contract.id)
    second = await use_case.execute(tenant_id=TENANT.value, contract_id=contract.id)

    assert [f.id for f in second] == [f.id for f in first]
    assert len(field_repo.created) == 1


@pytest.mark.asyncio
async def test_aggregation_keeps_max_confidence_candidate() -> None:
    contract = _contract()
    contract_repo = FakeContractRepo(contract)
    field_repo = FakeFieldRepo()
    use_case = ExtractFields(
        contract_repo=contract_repo,
        field_repo=field_repo,
        event_bus=FakeEventBus(),
        extractors=[
            FakeExtractor([_candidate(FieldName.EMAIL, "low@example.com", 0.60)]),
            FakeExtractor([_candidate(FieldName.EMAIL, "high@example.com", 0.97)]),
        ],
        confidence_threshold=0.8,
        metrics=FakeMetrics(),
    )
    fields = await use_case.execute(tenant_id=TENANT.value, contract_id=contract.id)
    assert len(fields) == 1
    assert fields[0].value == "high@example.com"
    assert fields[0].confidence == 0.97
