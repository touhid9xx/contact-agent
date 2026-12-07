"""Contract request/response schemas (Pydantic v2)."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator


class IngestRequest(BaseModel):
    contract_reference: str = Field(min_length=1)
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def _end_not_before_start(self) -> "IngestRequest":
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class ContractResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    uploaded_by: UUID
    status: str
    pdf_sha256: str
    pdf_path: str
    start_date: date | None
    end_date: date | None
    version: int
    created_at: datetime
    updated_at: datetime

    @field_validator("tenant_id", mode="before")
    @classmethod
    def _unwrap_tenant_id(cls, value: object, _info: ValidationInfo) -> object:
        # Domain TenantId VO -> plain UUID at the presentation boundary.
        return getattr(value, "value", value)


class ContractListResponse(BaseModel):
    items: list[ContractResponse]
    total: int
    limit: int
    offset: int
