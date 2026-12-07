"""Structured JSON logging (structlog) with PII redaction.

REDACT_FIELDS values are replaced with "***" before rendering, so emails,
phones, tokens and Authorization material never reach log sinks.
"""

import sys
from collections.abc import MutableMapping
from contextvars import ContextVar
from typing import Any

import structlog

REDACT_FIELDS: frozenset[str] = frozenset(
    {
        "email",
        "phone",
        "address",
        "dob",
        "password",
        "token",
        "authorization",
        "opencode_api_token",
        "jwt_secret_key",
        "postgres_password",
        "encryption_key",
    }
)

request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)


def _redact_processor(
    _logger: Any, _method: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    for key in list(event_dict.keys()):
        if key.lower() in REDACT_FIELDS:
            event_dict[key] = "***"
    return event_dict


def _add_request_id(
    _logger: Any, _method: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    request_id = request_id_ctx.get()
    if request_id and "request_id" not in event_dict:
        event_dict["request_id"] = request_id
    return event_dict


def configure_logging(level: str = "INFO") -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _add_request_id,
            _redact_processor,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40}.get(level.upper(), 20)
        ),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    return structlog.stdlib.get_logger(name)
