"""Reject an extraction batch: all fields back to needs_review, stay in queue."""

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from backend.application.ports import (
    AuditRepositoryPort,
    ContractRepositoryPort,
    EventBusPort,
    FieldRepositoryPort,
)
from backend.domain.entities import AuditLog, Contract
from backend.domain.events import OPERATOR_REVIEWED_TOPIC
from backend.domain.exceptions import ConflictError, ResourceNotFoundError
from backend.domain.value_objects import ContractStatus, TenantId


class RejectExtraction:
    def __init__(
        self,
        contract_repo: ContractRepositoryPort,
        field_repo: FieldRepositoryPort,
        audit_repo: AuditRepositoryPort,
        event_bus: EventBusPort,
    ) -> None:
        self._contract_repo = contract_repo
        self._field_repo = field_repo
        self._audit_repo = audit_repo
        self._event_bus = event_bus

    async def execute(
        self,
        *,
        tenant_id: UUID,
        contract_id: UUID,
        expected_version: int,
        reason: str | None,
        actor: str,
        request_id: str,
    ) -> Contract:
        contract = self._contract_repo.get_by_id(TenantId(tenant_id), contract_id)
        if contract is None:
            raise ResourceNotFoundError("contract not found")
        if contract.version != expected_version:
            raise ConflictError("stale version; contract already claimed or changed")
        if contract.status is not ContractStatus.NEEDS_REVIEW:
            raise ConflictError("contract is not awaiting review")

        for field in self._field_repo.list_by_contract(contract_id):
            if not field.needs_review:
                self._field_repo.update(replace(field, needs_review=True))

        updated = self._contract_repo.update(replace(contract, updated_at=datetime.now(UTC)))
        self._audit_repo.create(
            AuditLog(
                id=uuid4(),
                tenant_id=TenantId(tenant_id),
                actor=actor,
                action="contract.rejected",
                entity="contract",
                entity_id=contract.id,
                before={"status": contract.status.value, "version": contract.version},
                after={
                    "status": updated.status.value,
                    "version": updated.version,
                    "reason": reason,
                },
                request_id=request_id,
                timestamp=datetime.now(UTC),
            )
        )
        self._event_bus.publish(
            OPERATOR_REVIEWED_TOPIC,
            key=str(contract_id),
            payload={
                "event": OPERATOR_REVIEWED_TOPIC,
                "contract_id": str(contract_id),
                "tenant_id": str(tenant_id),
                "decision": "rejected",
                "actor": actor,
                "reason": reason,
            },
        )
        return updated
