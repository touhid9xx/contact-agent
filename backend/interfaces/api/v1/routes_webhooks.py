"""Inbound SMS webhook (textbee simulator): HMAC + timestamp + idempotency.

Security order: HMAC-SHA256 over the RAW body (X-Signature), timestamp
freshness (<=300s, replay protection), then idempotency-key dedup (24h TTL
in Redis) before any processing. STOP texts revoke SMS consent in the
TrackResponse use case.
"""

import hashlib
import hmac
import time
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import ValidationError as PydanticValidationError

from backend.application.ports import CachePort
from backend.application.use_cases.track_response import TrackResponse
from backend.core.config import Settings
from backend.core.logging import request_id_ctx
from backend.domain.exceptions import AuthenticationError, ValidationError
from backend.domain.value_objects import Channel
from backend.interfaces.deps import get_cache, get_settings, get_track_response
from backend.interfaces.schemas.webhooks import TextbeeInboundRequest, WebhookResponse

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

_TIMESTAMP_TOLERANCE_SECONDS = 300
_IDEMPOTENCY_TTL_SECONDS = 86_400


@router.post("/textbee/inbound", response_model=WebhookResponse)
async def textbee_inbound(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    cache: Annotated[CachePort, Depends(get_cache)],
    tracker: Annotated[TrackResponse, Depends(get_track_response)],
) -> WebhookResponse:
    if not settings.webhook_secret:
        raise HTTPException(status_code=503, detail="webhook secret not configured")

    raw_body = await request.body()
    signature = request.headers.get("x-signature", "").removeprefix("sha256=")
    expected = hmac.new(
        settings.webhook_secret.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise AuthenticationError("invalid webhook signature")

    timestamp_header = request.headers.get("x-timestamp", "")
    try:
        timestamp = int(timestamp_header)
    except ValueError:
        raise AuthenticationError("invalid webhook timestamp") from None
    if abs(int(time.time()) - timestamp) > _TIMESTAMP_TOLERANCE_SECONDS:
        raise AuthenticationError("stale webhook timestamp")

    try:
        payload = TextbeeInboundRequest.model_validate_json(raw_body)
    except PydanticValidationError as exc:
        raise ValidationError("invalid webhook payload") from exc

    idempotency_key = request.headers.get("x-idempotency-key")
    cache_key = f"webhook:textbee:{idempotency_key}" if idempotency_key else None
    if cache_key is not None and cache.get(cache_key) is not None:
        return WebhookResponse(status="duplicate")

    request_id = request.headers.get("x-request-id") or request_id_ctx.get() or "webhook"
    result = await tracker.execute(
        contract_id=payload.contract_id,
        channel=Channel.SMS,
        text=payload.text,
        payload=payload.payload_dict(),
        request_id=request_id,
    )
    if cache_key is not None:
        cache.set_if_absent(cache_key, "1", _IDEMPOTENCY_TTL_SECONDS)
    return WebhookResponse(status="recorded" if result is not None else "unmatched")
