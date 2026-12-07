"""Uniform error envelope for every failure path.

Shape: {"error": {"code": ..., "message": ..., "request_id": ...}}
Stack traces are never leaked; unexpected exceptions are logged server-side.
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.core.logging import get_logger, request_id_ctx
from backend.domain.exceptions import (
    AuthenticationError,
    ComplianceError,
    ConflictError,
    DomainError,
    EscalationError,
    EventStreamError,
    ExtractionError,
    NotificationError,
    PolicyViolationError,
    ResourceNotFoundError,
    ValidationError,
)

logger = get_logger(__name__)

# Ordered specific-first: isinstance matching picks the first hit.
_DOMAIN_ERROR_MAP: tuple[tuple[type[DomainError], int, str], ...] = (
    (ResourceNotFoundError, 404, "NOT_FOUND"),
    (PolicyViolationError, 403, "POLICY_VIOLATION"),
    (ComplianceError, 403, "COMPLIANCE_ERROR"),
    (ValidationError, 422, "VALIDATION_ERROR"),
    (ExtractionError, 422, "EXTRACTION_ERROR"),
    (NotificationError, 502, "NOTIFICATION_ERROR"),
    (EscalationError, 500, "ESCALATION_ERROR"),
    (EventStreamError, 502, "EVENT_STREAM_ERROR"),
    (AuthenticationError, 401, "UNAUTHORIZED"),
    (ConflictError, 409, "CONFLICT"),
)

_HTTP_CODE_MAP: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    422: "UNPROCESSABLE_ENTITY",
    429: "RATE_LIMITED",
    500: "INTERNAL_ERROR",
    502: "BAD_GATEWAY",
    503: "SERVICE_UNAVAILABLE",
}


def _request_id(request: Request) -> str:
    from_state = getattr(request.state, "request_id", None)
    if isinstance(from_state, str) and from_state:
        return from_state
    return request_id_ctx.get() or "unknown"


def _envelope(request: Request, status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": _request_id(request),
            }
        },
    )


async def _domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
    for error_type, status_code, code in _DOMAIN_ERROR_MAP:
        if isinstance(exc, error_type):
            return _envelope(request, status_code, code, str(exc) or code)
    return _envelope(request, 400, "DOMAIN_ERROR", str(exc) or "Domain error")


async def _http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = _HTTP_CODE_MAP.get(exc.status_code, "HTTP_ERROR")
    message = exc.detail if isinstance(exc.detail, str) else code
    return _envelope(request, exc.status_code, code, message)


async def _validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return _envelope(request, 422, "VALIDATION_ERROR", "Request validation failed")


async def _rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    return _envelope(request, 429, "RATE_LIMITED", "Rate limit exceeded")


async def _unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error("unhandled_exception", error_type=type(exc).__name__)
    return _envelope(request, 500, "INTERNAL_ERROR", "Internal server error")


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, _domain_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, _validation_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RateLimitExceeded, _rate_limit_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, _unhandled_handler)
