"""Escalation routes: tenant list, manual scan trigger, resolve (operator)."""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from backend.application.ports import EscalationRepositoryPort
from backend.application.use_cases.resolve_escalation import ResolveEscalation
from backend.application.use_cases.trigger_escalation import TriggerEscalations
from backend.core.logging import request_id_ctx
from backend.domain.entities import Escalation, User
from backend.domain.value_objects import EscalationStatus
from backend.interfaces.deps import (
    get_escalation_repository,
    get_resolve_escalation,
    get_trigger_escalations,
    require_operator,
)
from backend.interfaces.schemas.escalations import (
    EscalationListResponse,
    EscalationResponse,
    EscalationScanResponse,
)

router = APIRouter(prefix="/escalations", tags=["escalations"])


@router.get("", response_model=EscalationListResponse)
async def list_escalations(
    current_user: Annotated[User, Depends(require_operator)],
    escalation_repo: Annotated[EscalationRepositoryPort, Depends(get_escalation_repository)],
    status: Annotated[EscalationStatus | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> EscalationListResponse:
    tenant_id = current_user.tenant_id
    items = escalation_repo.list_by_tenant(tenant_id, status=status, limit=limit, offset=offset)
    total = escalation_repo.count_by_tenant(tenant_id, status=status)
    return EscalationListResponse(
        items=[EscalationResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/scan", response_model=EscalationScanResponse)
async def run_escalation_scan(
    current_user: Annotated[User, Depends(require_operator)],
    scanner: Annotated[TriggerEscalations, Depends(get_trigger_escalations)],
) -> EscalationScanResponse:
    summary = await scanner.execute(today=date.today())
    return EscalationScanResponse(
        scanned=summary.scanned, created=summary.created, already_open=summary.already_open
    )


@router.patch("/{escalation_id}/resolve", response_model=EscalationResponse)
async def resolve_escalation(
    escalation_id: UUID,
    request: Request,
    current_user: Annotated[User, Depends(require_operator)],
    resolver: Annotated[ResolveEscalation, Depends(get_resolve_escalation)],
) -> Escalation:
    request_id = getattr(request.state, "request_id", None) or request_id_ctx.get() or "unknown"
    return await resolver.execute(
        tenant_id=current_user.tenant_id.value,
        escalation_id=escalation_id,
        actor_id=current_user.id,
        actor=current_user.email,
        request_id=str(request_id),
    )
