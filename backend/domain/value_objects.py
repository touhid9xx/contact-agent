"""Domain value objects. Pure Python (frozen dataclasses / StrEnum)."""

from dataclasses import dataclass
from enum import StrEnum
from uuid import NAMESPACE_DNS, UUID, uuid5


@dataclass(frozen=True, slots=True)
class TenantId:
    """Tenant identity. Every aggregate row and JWT carries one."""

    value: UUID

    def __str__(self) -> str:
        return str(self.value)

    @classmethod
    def resolve(cls, value: str) -> "TenantId":
        """Accept a UUID string OR an organization name.

        Names map deterministically via uuid5(NAMESPACE_DNS, name) — the same
        derivation the dev seed uses — so login with tenant_id="noxbd" lands
        on the seeded tenant without a schema change.
        """
        text = value.strip()
        try:
            return cls(UUID(text))
        except ValueError:
            return cls(uuid5(NAMESPACE_DNS, text))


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
