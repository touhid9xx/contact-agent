"""Resolve an open escalation (human operator action, audited)."""

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from backend.application.ports import (
    AuditRepositoryPort,
    ContractRepositoryPort,
    EscalationRepositoryPort,
)
from backend.domain.entities import AuditLog, Escalation
from backend.domain.exceptions import ConflictError, ResourceNotFoundError
from backend.domain.value_objects import EscalationStatus, TenantId


class ResolveEscalation:
    def __init__(
        self,
        escalation_repo: EscalationRepositoryPort,
        contract_repo: ContractRepositoryPort,
        audit_repo: AuditRepositoryPort,
    ) -> None:
        self._escalation_repo = escalation_repo
        self._contract_repo = contract_repo
        self._audit_repo = audit_repo

    async def execute(
        self,
        *,
        tenant_id: UUID,
        escalation_id: UUID,
        actor_id: UUID,
        actor: str,
        request_id: str,
    ) -> Escalation:
        escalation = self._escalation_repo.get_by_id(escalation_id)
        if escalation is None:
            raise ResourceNotFoundError("escalation not found")
        contract = self._contract_repo.get_by_id(TenantId(tenant_id), escalation.contract_id)
        if contract is None:
            raise ResourceNotFoundError("escalation not found")
        if escalation.status is not EscalationStatus.OPEN:
            raise ConflictError("escalation is already resolved")

        resolved = self._escalation_repo.update(
            replace(
                escalation,
                status=EscalationStatus.RESOLVED,
                resolved_at=datetime.now(UTC),
                resolved_by=actor_id,
            )
        )
        self._audit_repo.create(
            AuditLog(
                id=uuid4(),
                tenant_id=TenantId(tenant_id),
                actor=actor,
                action="escalation.resolved",
                entity="escalation",
                entity_id=escalation.id,
                before={"status": escalation.status.value},
                after={"status": resolved.status.value},
                request_id=request_id,
                timestamp=datetime.now(UTC),
            )
        )
        return resolved
