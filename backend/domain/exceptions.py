"""Domain exception hierarchy.

Pure Python: no HTTP knowledge here. interfaces/errors.py maps each type to
an HTTP status + envelope code.
"""


class DomainError(Exception):
    """Base class for all domain errors."""


class ValidationError(DomainError):
    """Input or state failed a domain validation rule."""


class PolicyViolationError(DomainError):
    """Actor attempted an operation policy forbids (e.g. self-approval)."""


class ResourceNotFoundError(DomainError):
    """Referenced entity does not exist (in the caller's tenant)."""


class ExtractionError(DomainError):
    """Field extraction failed for a contract."""


class NotificationError(DomainError):
    """A channel dispatch failed."""


class EscalationError(DomainError):
    """Escalation lifecycle transition failed."""


class LlmError(DomainError):
    """The LLM endpoint call failed or returned an unusable payload (B9)."""


class ComplianceError(DomainError):
    """Consent/DNC/GDPR rule blocked the operation."""


class EventStreamError(DomainError):
    """Event publication/consumption failed."""


class AuthenticationError(DomainError):
    """Credentials or token are invalid/expired/revoked (added in B2)."""


class ConflictError(DomainError):
    """Operation conflicts with existing state, e.g. duplicate email (added in B2)."""
