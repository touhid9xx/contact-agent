"""Ingest contract metadata as JSON (no PDF): dedup by reference hash.

The synthetic sha256 is derived from tenant + contract_reference so a repeat
ingest of the same reference dedups exactly like a duplicate PDF upload.
"""

import hashlib
from dataclasses import replace
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from backend.application.ports import (
    ConsentRepositoryPort,
    ContractRepositoryPort,
    EventBusPort,
)
from backend.domain.entities import Contract, CustomerConsent
from backend.domain.events import CONTRACT_INGESTED_TOPIC
from backend.domain.exceptions import ConflictError, EventStreamError
from backend.domain.value_objects import Channel, ContractStatus, TenantId


class IngestContract:
    def __init__(
        self,
        contract_repo: ContractRepositoryPort,
        consent_repo: ConsentRepositoryPort,
        event_bus: EventBusPort,
    ) -> None:
        self._contract_repo = contract_repo
        self._consent_repo = consent_repo
        self._event_bus = event_bus

    async def execute(
        self,
        *,
        tenant_id: UUID,
        uploaded_by: UUID,
        contract_reference: str,
        start_date: date | None,
        end_date: date | None,
    ) -> Contract:
        tenant = TenantId(tenant_id)
        reference = contract_reference.strip()
        sha256 = hashlib.sha256(f"ingest:{tenant_id}:{reference}".encode()).hexdigest()
        existing = self._contract_repo.get_by_hash(tenant, sha256)
        if existing is not None:
            raise ConflictError(f"duplicate contract content; existing contract_id={existing.id}")

        now = datetime.now(UTC)
        contract = Contract(
            id=uuid4(),
            tenant_id=tenant,
            uploaded_by=uploaded_by,
            status=ContractStatus.UPLOADED,
            pdf_sha256=sha256,
            pdf_path="",
            start_date=start_date,
            end_date=end_date,
            version=1,
            created_at=now,
            updated_at=now,
        )
        created = self._contract_repo.create(contract)
        # Operator-attested EMAIL consent on file (revocable via STOP webhook, B8).
        self._consent_repo.create(
            CustomerConsent(
                id=uuid4(),
                contract_id=contract.id,
                channel=Channel.EMAIL,
                granted_at=now,
                revoked_at=None,
                ip_address="",
            )
        )
        try:
            self._event_bus.publish(
                CONTRACT_INGESTED_TOPIC,
                key=str(contract.id),
                payload={
                    "event": CONTRACT_INGESTED_TOPIC,
                    "contract_id": str(contract.id),
                    "tenant_id": str(tenant_id),
                    "pdf_sha256": sha256,
                    "source": "ingest",
                    "contract_reference": reference,
                    "occurred_at": now.isoformat(),
                },
            )
        except Exception as exc:
            try:
                self._contract_repo.update(
                    replace(created, status=ContractStatus.DELETED, updated_at=datetime.now(UTC))
                )
            except Exception:
                pass  # compensation is best-effort; the publish error is the signal
            raise EventStreamError("failed to publish contract.ingested event") from exc
        return created
