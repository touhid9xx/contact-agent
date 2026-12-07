"""Operator queue request/response schemas (Pydantic v2)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from backend.interfaces.schemas.contracts import ContractResponse
from backend.interfaces.schemas.extraction import ExtractedFieldResponse


class QueueResponse(BaseModel):
    items: list[ContractResponse]
    total: int
    limit: int
    offset: int


class OperatorContractDetailResponse(BaseModel):
    contract: ContractResponse
    fields: list[ExtractedFieldResponse]


class ClaimRequest(BaseModel):
    contract_id: UUID
    version: int = Field(ge=1)


class VersionedContractRequest(BaseModel):
    version: int = Field(ge=1)


class RejectRequest(VersionedContractRequest):
    reason: str | None = None


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    actor: str
    action: str
    entity: str
    entity_id: UUID
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    request_id: str
    timestamp: datetime

    @field_validator("tenant_id", mode="before")
    @classmethod
    def _unwrap_tenant_id(cls, value: object, _info: ValidationInfo) -> object:
        return getattr(value, "value", value)
