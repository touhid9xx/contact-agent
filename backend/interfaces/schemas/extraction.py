"""Extraction request/response schemas (Pydantic v2)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ExtractedFieldResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    contract_id: UUID
    field_name: str
    value: str
    confidence: float
    method: str
    source_span: str
    needs_review: bool
    version: int
    created_at: datetime


class FieldReviewRequest(BaseModel):
    value: str = Field(min_length=1)
    version: int = Field(ge=1)


class ExtractionRunRequest(BaseModel):
    contract_id: UUID


class ExtractionRunResponse(BaseModel):
    contract_id: UUID
    fields_extracted: int
    needs_review_count: int
