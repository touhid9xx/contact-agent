"""Operator queue actions: claim (atomic via version CAS) and approve.

Claim semantics: the expected_version check + repository version bump make
concurrent claims safe — the loser gets ConflictError (409) instead of both
operators working the same contract. This is the portable equivalent of
SELECT ... FOR UPDATE SKIP LOCKED for this codebase (SQLite-safe).
"""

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
from backend.domain.exceptions import ConflictError, ResourceNotFoundError, ValidationError
from backend.domain.value_objects import ContractStatus, TenantId


def _get_contract(
    contract_repo: ContractRepositoryPort, tenant_id: UUID, contract_id: UUID
) -> Contract:
    contract = contract_repo.get_by_id(TenantId(tenant_id), contract_id)
    if contract is None:
        raise ResourceNotFoundError("contract not found")
    return contract


def _check_version(contract: Contract, expected_version: int) -> None:
    if contract.version != expected_version:
        raise ConflictError("stale version; contract already claimed or changed")


def _audit(
    *,
    tenant_id: UUID,
    actor: str,
    action: str,
    contract: Contract,
    after_status: str,
    request_id: str,
    extra_after: dict[str, object] | None = None,
) -> AuditLog:
    after: dict[str, object] = {"status": after_status, "version": contract.version}
    if extra_after:
        after.update(extra_after)
    return AuditLog(
        id=uuid4(),
        tenant_id=TenantId(tenant_id),
        actor=actor,
        action=action,
        entity="contract",
        entity_id=contract.id,
        before={"status": contract.status.value, "version": contract.version},
        after=after,
        request_id=request_id,
        timestamp=datetime.now(UTC),
    )


class ClaimContract:
    """Atomically bump the contract version to claim it for review."""

    def __init__(
        self,
        contract_repo: ContractRepositoryPort,
        audit_repo: AuditRepositoryPort,
    ) -> None:
        self._contract_repo = contract_repo
        self._audit_repo = audit_repo

    async def execute(
        self,
        *,
        tenant_id: UUID,
        contract_id: UUID,
        expected_version: int,
        actor: str,
        request_id: str,
    ) -> Contract:
        contract = _get_contract(self._contract_repo, tenant_id, contract_id)
        _check_version(contract, expected_version)
        claimed = self._contract_repo.update(replace(contract, updated_at=datetime.now(UTC)))
        self._audit_repo.create(
            _audit(
                tenant_id=tenant_id,
                actor=actor,
                action="contract.claimed",
                contract=contract,
                after_status=claimed.status.value,
                request_id=request_id,
            )
        )
        return claimed


class ApproveExtraction:
    """Approve a reviewed extraction: contract NEEDS_REVIEW -> SCHEDULED."""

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
        actor: str,
        request_id: str,
    ) -> Contract:
        contract = _get_contract(self._contract_repo, tenant_id, contract_id)
        _check_version(contract, expected_version)
        if contract.status is not ContractStatus.NEEDS_REVIEW:
            raise ConflictError("contract is not awaiting review")
        pending = [
            field for field in self._field_repo.list_by_contract(contract_id) if field.needs_review
        ]
        if pending:
            raise ValidationError(f"{len(pending)} field(s) still need review before approval")
        updated = self._contract_repo.update(
            replace(
                contract,
                status=ContractStatus.SCHEDULED,
                updated_at=datetime.now(UTC),
            )
        )
        self._audit_repo.create(
            _audit(
                tenant_id=tenant_id,
                actor=actor,
                action="contract.approved",
                contract=contract,
                after_status=updated.status.value,
                request_id=request_id,
            )
        )
        self._event_bus.publish(
            OPERATOR_REVIEWED_TOPIC,
            key=str(contract_id),
            payload={
                "event": OPERATOR_REVIEWED_TOPIC,
                "contract_id": str(contract_id),
                "tenant_id": str(tenant_id),
                "decision": "approved",
                "actor": actor,
            },
        )
        return updated
