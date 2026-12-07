"""Operator queue request/response schemas (Pydantic v2)."""

from uuid import UUID

from pydantic import BaseModel, Field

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
