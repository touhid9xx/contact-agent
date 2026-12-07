"""Human review of one extracted field (optimistic version check + audit)."""

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from backend.application.ports import (
    AuditRepositoryPort,
    ContractRepositoryPort,
    FieldRepositoryPort,
)
from backend.domain.entities import AuditLog, ExtractedField
from backend.domain.exceptions import ResourceNotFoundError
from backend.domain.value_objects import ExtractionMethod, TenantId


class ReviewField:
    def __init__(
        self,
        contract_repo: ContractRepositoryPort,
        field_repo: FieldRepositoryPort,
        audit_repo: AuditRepositoryPort,
    ) -> None:
        self._contract_repo = contract_repo
        self._field_repo = field_repo
        self._audit_repo = audit_repo

    async def execute(
        self,
        *,
        tenant_id: UUID,
        field_id: UUID,
        expected_version: int,
        new_value: str,
        actor: str,
        request_id: str,
    ) -> ExtractedField:
        field = self._field_repo.get_by_id(field_id)
        if field is None:
            raise ResourceNotFoundError("extracted field not found")
        # Tenant scope: the owning contract must belong to the caller's tenant.
        contract = self._contract_repo.get_by_id(TenantId(tenant_id), field.contract_id)
        if contract is None:
            raise ResourceNotFoundError("extracted field not found")

        reviewed = replace(
            field,
            value=new_value,
            method=ExtractionMethod.MANUAL,
            needs_review=False,
            version=expected_version,
        )
        updated = self._field_repo.update(reviewed)
        self._audit_repo.create(
            AuditLog(
                id=uuid4(),
                tenant_id=TenantId(tenant_id),
                actor=actor,
                action="field.reviewed",
                entity="extracted_field",
                entity_id=field.id,
                before={"value": field.value, "needs_review": field.needs_review},
                after={"value": updated.value, "needs_review": updated.needs_review},
                request_id=request_id,
                timestamp=datetime.now(UTC),
            )
        )
        return updated
