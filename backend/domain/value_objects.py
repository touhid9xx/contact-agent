"""Domain value objects. Pure Python (frozen dataclasses / StrEnum)."""

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


@dataclass(frozen=True, slots=True)
class TenantId:
    """Tenant identity. Every aggregate row and JWT carries one."""

    value: UUID

    def __str__(self) -> str:
        return str(self.value)


class Role(StrEnum):
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"


class ContractStatus(StrEnum):
    UPLOADED = "uploaded"
    EXTRACTING = "extracting"
    NEEDS_REVIEW = "needs_review"
    SCHEDULED = "scheduled"
    NOTIFIED = "notified"
    RESPONDED = "responded"
    ESCALATED = "escalated"
    EXPIRED = "expired"
    DELETED = "deleted"


class Channel(StrEnum):
    EMAIL = "email"
    SMS = "sms"
    VOICE = "voice"


class FieldName(StrEnum):
    DOB = "dob"
    START_DATE = "start_date"
    END_DATE = "end_date"
    EMAIL = "email"
    PHONE = "phone"
    ADDRESS = "address"


class ExtractionMethod(StrEnum):
    REGEX = "regex"
    NER = "ner"
    MANUAL = "manual"


class NotificationStatus(StrEnum):
    SCHEDULED = "scheduled"
    SENT = "sent"
    FAILED = "failed"
    SKIPPED = "skipped"


class EscalationStatus(StrEnum):
    OPEN = "open"
    RESOLVED = "resolved"


class AmdResult(StrEnum):
    HUMAN = "HUMAN"
    VOICEMAIL = "VOICEMAIL"
    IVR = "IVR"
    ANSWERING_MACHINE = "ANSWERING_MACHINE"
