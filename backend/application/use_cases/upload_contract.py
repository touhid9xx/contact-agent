"""Upload a contract PDF: validate -> dedup by hash -> store -> persist -> emit.

Rollback-safety (simplified outbox for B4): the row commits first, then the
Kafka event publishes; if publishing fails the contract is soft-deleted as
compensation and EventStreamError propagates. A transactional outbox table
replaces this in a later hardening stage (see agent.md).
"""

import hashlib
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from backend.application.ports import (
    ConsentRepositoryPort,
    ContractRepositoryPort,
    EventBusPort,
    PdfStoragePort,
    VirusScanPort,
)
from backend.domain.entities import Contract, CustomerConsent
from backend.domain.events import CONTRACT_INGESTED_TOPIC
from backend.domain.exceptions import ConflictError, EventStreamError, ValidationError
from backend.domain.value_objects import Channel, ContractStatus, TenantId

_PDF_MAGIC = b"%PDF-"


class UploadContract:
    def __init__(
        self,
        contract_repo: ContractRepositoryPort,
        consent_repo: ConsentRepositoryPort,
        pdf_storage: PdfStoragePort,
        event_bus: EventBusPort,
        virus_scanner: VirusScanPort,
        *,
        max_bytes: int,
    ) -> None:
        self._contract_repo = contract_repo
        self._consent_repo = consent_repo
        self._pdf_storage = pdf_storage
        self._event_bus = event_bus
        self._virus_scanner = virus_scanner
        self._max_bytes = max_bytes

    async def execute(
        self, *, tenant_id: UUID, uploaded_by: UUID, filename: str, content: bytes
    ) -> Contract:
        if len(content) > self._max_bytes:
            raise ValidationError(f"file exceeds maximum size of {self._max_bytes} bytes")
        if not content.startswith(_PDF_MAGIC):
            raise ValidationError("file is not a PDF (magic bytes check failed)")
        if not self._virus_scanner.scan(content):
            raise ValidationError("file rejected by virus scan")

        tenant = TenantId(tenant_id)
        sha256 = hashlib.sha256(content).hexdigest()
        existing = self._contract_repo.get_by_hash(tenant, sha256)
        if existing is not None:
            raise ConflictError(f"duplicate contract content; existing contract_id={existing.id}")

        contract_id = uuid4()
        pdf_path = self._pdf_storage.save(
            tenant_id=tenant, contract_id=contract_id, sha256=sha256, content=content
        )
        now = datetime.now(UTC)
        contract = Contract(
            id=contract_id,
            tenant_id=tenant,
            uploaded_by=uploaded_by,
            status=ContractStatus.UPLOADED,
            pdf_sha256=sha256,
            pdf_path=pdf_path,
            start_date=None,
            end_date=None,
            version=1,
            created_at=now,
            updated_at=now,
        )
        created = self._contract_repo.create(contract)
        # Operator-attested EMAIL consent on file (revocable via STOP webhook, B8).
        self._consent_repo.create(
            CustomerConsent(
                id=uuid4(),
                contract_id=contract_id,
                channel=Channel.EMAIL,
                granted_at=now,
                revoked_at=None,
                ip_address="",
            )
        )
        try:
            self._event_bus.publish(
                CONTRACT_INGESTED_TOPIC,
                key=str(contract_id),
                payload={
                    "event": CONTRACT_INGESTED_TOPIC,
                    "contract_id": str(contract_id),
                    "tenant_id": str(tenant_id),
                    "pdf_sha256": sha256,
                    "source": "upload",
                    "filename": filename,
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
