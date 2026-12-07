"""Agent routes: decide a notification channel (LLM + fallback), list decisions."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from backend.application.ports import DecisionRepositoryPort
from backend.application.use_cases.decide_notification_channel import DecideNotificationChannel
from backend.core.logging import request_id_ctx
from backend.domain.entities import AgentDecision, User
from backend.interfaces.deps import (
    get_agent_decider,
    get_decision_repository,
    require_operator,
)
from backend.interfaces.schemas.agent import (
    AgentDecisionListResponse,
    AgentDecisionResponse,
    DecideRequest,
)

router = APIRouter(prefix="/agent", tags=["agent"])


@router.post("/decide", response_model=AgentDecisionResponse)
async def decide_channel(
    body: DecideRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_operator)],
    decider: Annotated[DecideNotificationChannel, Depends(get_agent_decider)],
) -> AgentDecision:
    request_id = getattr(request.state, "request_id", None) or request_id_ctx.get() or "unknown"
    return await decider.execute(
        tenant_id=current_user.tenant_id.value,
        contract_id=body.contract_id,
        template=body.template,
        actor=current_user.email,
        request_id=str(request_id),
        today=date.today(),
    )


@router.get("/decisions", response_model=AgentDecisionListResponse)
async def list_decisions(
    current_user: Annotated[User, Depends(require_operator)],
    decision_repo: Annotated[DecisionRepositoryPort, Depends(get_decision_repository)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> AgentDecisionListResponse:
    items = decision_repo.list_recent(current_user.tenant_id, limit=limit)
    return AgentDecisionListResponse(
        items=[AgentDecisionResponse.model_validate(item) for item in items],
        limit=limit,
    )
