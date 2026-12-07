"""GDPR/retention/DNC request/response schemas (Pydantic v2)."""

from uuid import UUID

from pydantic import BaseModel


class EraseResponse(BaseModel):
    contract_id: UUID
    erased: bool


class RetentionRunRequest(BaseModel):
    dry_run: bool = True


class RetentionReportResponse(BaseModel):
    contracts_purged: int
    notifications_purged: int
    audit_purged: int
    dry_run: bool


class DncListResponse(BaseModel):
    items: list[str]
    total: int


class DncAddRequest(BaseModel):
    phone: str


class DncAddResponse(BaseModel):
    phone: str
    blocked: bool
