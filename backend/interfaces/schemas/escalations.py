"""Escalation request/response schemas (Pydantic v2)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class EscalationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    contract_id: UUID
    triggered_at: datetime
    resolved_at: datetime | None
    resolved_by: UUID | None
    status: str
    reason: str


class EscalationListResponse(BaseModel):
    items: list[EscalationResponse]
    total: int
    limit: int
    offset: int


class EscalationScanResponse(BaseModel):
    scanned: int
    created: int
    already_open: int
