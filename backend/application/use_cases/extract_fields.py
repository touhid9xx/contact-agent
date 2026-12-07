"""Run all extractors for a contract, aggregate by max confidence, persist.

Fields below the confidence threshold are flagged needs_review and the
contract moves to NEEDS_REVIEW; otherwise it becomes SCHEDULED. Re-running
is idempotent: existing fields are returned untouched. Every extracted
field feeds the confidence histogram; fields.extracted (and per-field
field.needs_review) events publish to Kafka.
"""

from dataclasses import replace
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from backend.application.ports import (
    ContractRepositoryPort,
    EventBusPort,
    ExtractionPort,
    FieldRepositoryPort,
    MetricsPort,
    RawFieldCandidate,
)
from backend.domain.entities import ExtractedField
from backend.domain.events import (
    CONTRACT_INGESTED_TOPIC,
    FIELD_NEEDS_REVIEW_TOPIC,
    FIELDS_EXTRACTED_TOPIC,
)
from backend.domain.exceptions import ResourceNotFoundError
from backend.domain.value_objects import ContractStatus, FieldName, TenantId

# Re-exported for consumer wiring readability (topic constants live in domain).
__all__ = ["CONTRACT_INGESTED_TOPIC", "ExtractFields"]


def _parse_iso_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _merge_candidates(candidates: list[RawFieldCandidate]) -> dict[FieldName, RawFieldCandidate]:
    best: dict[FieldName, RawFieldCandidate] = {}
    for candidate in candidates:
        current = best.get(candidate.field_name)
        if current is None or candidate.confidence > current.confidence:
            best[candidate.field_name] = candidate
    return best


class ExtractFields:
    def __init__(
        self,
        contract_repo: ContractRepositoryPort,
        field_repo: FieldRepositoryPort,
        event_bus: EventBusPort,
        extractors: list[ExtractionPort],
        *,
        confidence_threshold: float,
        metrics: MetricsPort,
    ) -> None:
        self._contract_repo = contract_repo
        self._field_repo = field_repo
        self._event_bus = event_bus
        self._extractors = extractors
        self._confidence_threshold = confidence_threshold
        self._metrics = metrics

    async def execute(self, *, tenant_id: UUID, contract_id: UUID) -> list[ExtractedField]:
        tenant = TenantId(tenant_id)
        contract = self._contract_repo.get_by_id(tenant, contract_id)
        if contract is None:
            raise ResourceNotFoundError("contract not found")

        existing = self._field_repo.list_by_contract(contract_id)
        if existing:
            return existing

        candidates: list[RawFieldCandidate] = []
        for extractor in self._extractors:
            candidates.extend(
                extractor.extract(contract_id=contract_id, pdf_path=contract.pdf_path)
            )
        merged = _merge_candidates(candidates)

        now = datetime.now(UTC)
        fields: list[ExtractedField] = []
        for candidate in merged.values():
            self._metrics.record_extraction(candidate.confidence)
            field = ExtractedField(
                id=uuid4(),
                contract_id=contract_id,
                field_name=candidate.field_name,
                value=candidate.value,
                confidence=candidate.confidence,
                method=candidate.method,
                source_span=candidate.source_span,
                needs_review=candidate.confidence < self._confidence_threshold,
                version=1,
                created_at=now,
            )
            fields.append(self._field_repo.create(field))

        needs_review_count = sum(1 for field in fields if field.needs_review)
        new_status = ContractStatus.NEEDS_REVIEW if needs_review_count else ContractStatus.SCHEDULED
        # Sync extracted start/end dates onto the contract row for scheduling (B7).
        synced = replace(contract, status=new_status, updated_at=now)
        for field in fields:
            if field.field_name is FieldName.START_DATE:
                parsed_start = _parse_iso_date(field.value)
                if parsed_start is not None:
                    synced = replace(synced, start_date=parsed_start)
            elif field.field_name is FieldName.END_DATE:
                parsed_end = _parse_iso_date(field.value)
                if parsed_end is not None:
                    synced = replace(synced, end_date=parsed_end)
        self._contract_repo.update(synced)

        for field in fields:
            if field.needs_review:
                self._event_bus.publish(
                    FIELD_NEEDS_REVIEW_TOPIC,
                    key=str(contract_id),
                    payload={
                        "event": FIELD_NEEDS_REVIEW_TOPIC,
                        "contract_id": str(contract_id),
                        "tenant_id": str(tenant_id),
                        "field_id": str(field.id),
                        "field_name": field.field_name.value,
                        "confidence": field.confidence,
                    },
                )
        self._event_bus.publish(
            FIELDS_EXTRACTED_TOPIC,
            key=str(contract_id),
            payload={
                "event": FIELDS_EXTRACTED_TOPIC,
                "contract_id": str(contract_id),
                "tenant_id": str(tenant_id),
                "field_count": len(fields),
                "needs_review_count": needs_review_count,
            },
        )
        return fields
