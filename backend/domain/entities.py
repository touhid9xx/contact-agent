"""Domain entities. Plain frozen dataclasses — no ORM, no pydantic, no I/O.

Vendor payloads never appear here: extracted values are plain strings
(encryption is a persistence concern), event payloads are plain dicts.
"""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID

from backend.domain.value_objects import (
    AmdResult,
    Channel,
    ContractStatus,
    EscalationStatus,
    ExtractionMethod,
    FieldName,
    NotificationStatus,
    Role,
    TenantId,
)


@dataclass(frozen=True, slots=True)
class User:
    id: UUID
    tenant_id: TenantId
    email: str
    hashed_password: str
    role: Role
    is_active: bool
    created_at: datetime


@dataclass(frozen=True, slots=True)
class Contract:
    id: UUID
    tenant_id: TenantId
    uploaded_by: UUID
    status: ContractStatus
    pdf_sha256: str
    pdf_path: str
    start_date: date | None
    end_date: date | None
    version: int
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class ExtractedField:
    id: UUID
    contract_id: UUID
    field_name: FieldName
    value: str
    confidence: float
    method: ExtractionMethod
    source_span: str
    needs_review: bool
    version: int
    created_at: datetime


@dataclass(frozen=True, slots=True)
class Notification:
    id: UUID
    contract_id: UUID
    template: str
    channel: Channel
    scheduled_date: date
    status: NotificationStatus
    sent_at: datetime | None
    version: int


@dataclass(frozen=True, slots=True)
class CustomerResponse:
    id: UUID
    contract_id: UUID
    channel: Channel
    payload: dict[str, Any]
    received_at: datetime


@dataclass(frozen=True, slots=True)
class CustomerConsent:
    id: UUID
    contract_id: UUID
    channel: Channel
    granted_at: datetime
    revoked_at: datetime | None
    ip_address: str


@dataclass(frozen=True, slots=True)
class AgentDecision:
    id: UUID
    contract_id: UUID
    chosen_channel: Channel
    reasoning: str
    tool_calls: list[dict[str, Any]]
    outcome: str
    prompt_version: str
    llm_model: str
    temperature: float
    llm_base_url: str
    mlflow_run_id: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class Escalation:
    id: UUID
    contract_id: UUID
    triggered_at: datetime
    resolved_at: datetime | None
    resolved_by: UUID | None
    status: EscalationStatus
    reason: str


@dataclass(frozen=True, slots=True)
class AuditLog:
    id: UUID
    tenant_id: TenantId
    actor: str
    action: str
    entity: str
    entity_id: UUID
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    request_id: str
    timestamp: datetime


@dataclass(frozen=True, slots=True)
class VoiceCall:
    id: UUID
    contract_id: UUID
    call_id: str
    amd_result: AmdResult
    tts_used: bool
    duration_seconds: int
    recording_path: str
    dnc_checked: bool
    consent_checked: bool
    created_at: datetime
