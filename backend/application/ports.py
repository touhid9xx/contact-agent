"""Application ports (typing.Protocol) + small DTOs.

Application imports domain only. Adapters in infrastructure/ implement these;
tests substitute fakes. Vendor exceptions (PyJWT, redis, SQLAlchemy) never
cross these boundaries — adapters translate them to domain exceptions.
"""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Protocol
from uuid import UUID

from backend.domain.entities import (
    AgentDecision,
    AuditLog,
    Contract,
    CustomerConsent,
    CustomerResponse,
    Escalation,
    ExtractedField,
    Notification,
    User,
    VoiceCall,
)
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
class IssuedToken:
    token: str
    jti: str
    expires_at: datetime
    expires_in: int


@dataclass(frozen=True, slots=True)
class TokenPair:
    access_token: str
    refresh_token: str
    expires_in: int


@dataclass(frozen=True, slots=True)
class TokenClaims:
    subject: UUID
    tenant_id: TenantId
    role: Role
    token_type: str
    jti: str
    expires_at: datetime


class UserRepositoryPort(Protocol):
    def create(self, user: User) -> User: ...

    def get_by_email(self, tenant_id: TenantId, email: str) -> User | None: ...

    def get_by_id(self, tenant_id: TenantId, user_id: UUID) -> User | None: ...


class PasswordHasherPort(Protocol):
    def hash(self, password: str) -> str: ...

    def verify(self, password: str, password_hash: str) -> bool: ...


class TokenIssuerPort(Protocol):
    def create_access_token(
        self, *, user_id: UUID, tenant_id: TenantId, role: Role
    ) -> IssuedToken: ...

    def create_refresh_token(
        self, *, user_id: UUID, tenant_id: TenantId, role: Role
    ) -> IssuedToken: ...

    def decode_access_token(self, token: str) -> TokenClaims: ...

    def decode_refresh_token(self, token: str) -> TokenClaims: ...


class RefreshBlacklistPort(Protocol):
    def revoke(self, jti: str, ttl_seconds: int) -> None: ...

    def is_revoked(self, jti: str) -> bool: ...


class ContractRepositoryPort(Protocol):
    def create(self, contract: Contract) -> Contract: ...

    def get_by_id(self, tenant_id: TenantId, contract_id: UUID) -> Contract | None: ...

    def get_by_id_any_tenant(self, contract_id: UUID) -> Contract | None:
        """System-context lookup (webhook/scheduler — no tenant filter)."""
        ...

    def get_by_hash(self, tenant_id: TenantId, pdf_sha256: str) -> Contract | None: ...

    def list_by_tenant(
        self,
        tenant_id: TenantId,
        *,
        status: ContractStatus | None = None,
        limit: int = 100,
        offset: int = 0,
        include_deleted: bool = False,
    ) -> list[Contract]: ...

    def count_by_tenant(
        self,
        tenant_id: TenantId,
        *,
        status: ContractStatus | None = None,
        include_deleted: bool = False,
    ) -> int: ...

    def list_by_status(
        self, status: ContractStatus, *, limit: int = 100, offset: int = 0
    ) -> list[Contract]:
        """System-wide scan (scheduler only — no tenant filter)."""
        ...

    def update(self, contract: Contract) -> Contract: ...

    def delete(self, contract_id: UUID) -> bool:
        """Hard-erase the contract and all child rows (GDPR erasure/retention)."""
        ...


class FieldRepositoryPort(Protocol):
    def create(self, field: ExtractedField) -> ExtractedField: ...

    def get_by_id(self, field_id: UUID) -> ExtractedField | None: ...

    def list_by_contract(self, contract_id: UUID) -> list[ExtractedField]: ...

    def update(self, field: ExtractedField) -> ExtractedField: ...

    def count_needs_review_by_tenant(self, tenant_id: TenantId) -> int: ...


class NotificationRepositoryPort(Protocol):
    def create(self, notification: Notification) -> Notification: ...

    def get_by_id(self, notification_id: UUID) -> Notification | None: ...

    def find_by_unique_key(
        self, contract_id: UUID, template: str, scheduled_date: date
    ) -> Notification | None: ...

    def upsert(self, notification: Notification) -> Notification: ...

    def list_by_contract(self, contract_id: UUID) -> list[Notification]: ...

    def list_by_tenant(
        self,
        tenant_id: TenantId,
        *,
        status: NotificationStatus | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Notification]: ...

    def count_by_tenant(
        self, tenant_id: TenantId, *, status: NotificationStatus | None = None
    ) -> int: ...

    def daily_counts(self, tenant_id: TenantId, *, since: date) -> list[tuple[date, str, int]]: ...

    def count_by_channel(self, tenant_id: TenantId, channel: Channel) -> int: ...

    def delete_older_than(self, cutoff: date, *, dry_run: bool = False) -> int:
        """System-wide retention purge by scheduled_date (count when dry_run)."""
        ...

    def list_by_status(
        self, status: NotificationStatus, *, limit: int = 100, offset: int = 0
    ) -> list[Notification]:
        """System-wide scan (escalation tracker only — no tenant filter)."""
        ...

    def update(self, notification: Notification) -> Notification: ...


class ResponseRepositoryPort(Protocol):
    def create(self, response: CustomerResponse) -> CustomerResponse: ...

    def list_by_contract(self, contract_id: UUID) -> list[CustomerResponse]: ...


class ConsentRepositoryPort(Protocol):
    def create(self, consent: CustomerConsent) -> CustomerConsent: ...

    def get_active(self, contract_id: UUID, channel: Channel) -> CustomerConsent | None: ...

    def list_by_contract(self, contract_id: UUID) -> list[CustomerConsent]: ...

    def update(self, consent: CustomerConsent) -> CustomerConsent: ...


class DecisionRepositoryPort(Protocol):
    def create(self, decision: AgentDecision) -> AgentDecision: ...

    def list_by_contract(self, contract_id: UUID) -> list[AgentDecision]: ...

    def list_recent(self, tenant_id: TenantId, limit: int = 50) -> list[AgentDecision]: ...


class AuditRepositoryPort(Protocol):
    def create(self, entry: AuditLog) -> AuditLog: ...

    def list_by_tenant(
        self, tenant_id: TenantId, *, limit: int = 100, offset: int = 0
    ) -> list[AuditLog]: ...

    def list_by_entity(self, entity: str, entity_id: UUID) -> list[AuditLog]: ...

    def delete_older_than(self, cutoff: datetime, *, dry_run: bool = False) -> int:
        """Retention purge by timestamp (count when dry_run)."""
        ...


class VoiceRepositoryPort(Protocol):
    def create(self, call: VoiceCall) -> VoiceCall: ...

    def get_by_call_id(self, call_id: str) -> VoiceCall | None: ...

    def list_by_contract(self, contract_id: UUID) -> list[VoiceCall]: ...

    def list_by_tenant(self, tenant_id: TenantId, *, limit: int = 100) -> list[VoiceCall]: ...


class CachePort(Protocol):
    def get(self, key: str) -> str | None: ...

    def set(self, key: str, value: str, ttl_seconds: int) -> None: ...

    def set_if_absent(self, key: str, value: str, ttl_seconds: int) -> bool: ...

    def delete(self, key: str) -> None: ...


class EventBusPort(Protocol):
    """Domain-event publisher (Kafka in prod, StrikeMQ-compatible locally)."""

    def publish(self, topic: str, key: str, payload: dict[str, Any]) -> None: ...


class PdfStoragePort(Protocol):
    def save(
        self, *, tenant_id: TenantId, contract_id: UUID, sha256: str, content: bytes
    ) -> str: ...


class VirusScanPort(Protocol):
    def scan(self, content: bytes) -> bool:
        """True = clean, False = infected."""
        ...


@dataclass(frozen=True, slots=True)
class RawFieldCandidate:
    """One extractor's guess for a field, before confidence aggregation."""

    field_name: FieldName
    value: str
    confidence: float
    method: ExtractionMethod
    source_span: str


class ExtractionPort(Protocol):
    def extract(self, *, contract_id: UUID, pdf_path: str) -> list[RawFieldCandidate]: ...


class MetricsPort(Protocol):
    def record_extraction(self, confidence: float) -> None: ...

    def record_notification(self, channel: str, status: str) -> None: ...

    def record_escalation(self) -> None: ...

    def record_agent_decision(self, outcome: str) -> None: ...

    def record_voice_call(self, amd_result: str) -> None: ...


class EscalationRepositoryPort(Protocol):
    def create(self, escalation: Escalation) -> Escalation: ...

    def get_by_id(self, escalation_id: UUID) -> Escalation | None: ...

    def get_open(self, contract_id: UUID) -> Escalation | None: ...

    def list_by_contract(self, contract_id: UUID) -> list[Escalation]: ...

    def list_by_tenant(
        self,
        tenant_id: TenantId,
        *,
        status: EscalationStatus | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Escalation]: ...

    def count_by_tenant(
        self, tenant_id: TenantId, *, status: EscalationStatus | None = None
    ) -> int: ...

    def update(self, escalation: Escalation) -> Escalation: ...


@dataclass(frozen=True, slots=True)
class SendResult:
    ok: bool
    error: str | None = None


class ChannelSenderPort(Protocol):
    def send(self, *, recipient: str, subject: str, body: str) -> SendResult: ...


class ChannelRegistryPort(Protocol):
    def get(self, channel: Channel) -> ChannelSenderPort: ...


class TemplateRendererPort(Protocol):
    def render(
        self, template: str, channel: Channel, context: dict[str, str]
    ) -> tuple[str, str]: ...


@dataclass(frozen=True, slots=True)
class VoiceCallPlacement:
    """Telephony placement result (provider call id + talk duration)."""

    call_id: str
    duration_seconds: int


class AmdPort(Protocol):
    """Answering-machine detection on the answered call audio."""

    def classify(self, *, recipient: str, audio_ref: str) -> AmdResult: ...


class TtsPort(Protocol):
    """Text-to-speech: renders text to a playable audio reference."""

    def synthesize(self, *, text: str, channel: Channel) -> str: ...


class VoiceCallPort(Protocol):
    """Places the outbound call and plays the synthesized audio."""

    def place(self, *, recipient: str, audio_ref: str) -> VoiceCallPlacement: ...


class DncPort(Protocol):
    """Do-not-call registry check (TCPA)."""

    def is_blocked(self, recipient: str) -> bool: ...

    def list_blocked(self) -> list[str]: ...

    def add(self, recipient: str) -> None: ...


class MlflowPort(Protocol):
    """Experiment tracking for agent decisions (fail-soft: "" when down)."""

    def log_decision(self, decision: AgentDecision) -> str: ...


@dataclass(frozen=True, slots=True)
class LlmCompletion:
    """One chat completion: raw model text + provenance for AgentDecision rows."""

    text: str
    model: str
    base_url: str
    temperature: float


class LlmPort(Protocol):
    """Chat-completion surface (OpenCode endpoint in prod, fake in tests/dev).

    Implementations raise backend.domain.exceptions.LlmError on transport,
    HTTP, or malformed-payload failures — callers apply fallback policy.
    """

    def complete(self, *, system: str, user: str) -> LlmCompletion: ...
