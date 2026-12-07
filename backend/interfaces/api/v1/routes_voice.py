"""Voice routes: place a TCPA-guarded call, list calls per contract (operator)."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from backend.application.ports import ContractRepositoryPort, VoiceRepositoryPort
from backend.application.use_cases.place_voice_call import PlaceVoiceCall
from backend.core.logging import request_id_ctx
from backend.domain.entities import User, VoiceCall
from backend.domain.exceptions import ResourceNotFoundError
from backend.interfaces.deps import (
    get_contract_repository,
    get_voice_caller,
    get_voice_repository,
    require_operator,
)
from backend.interfaces.schemas.voice import (
    VoiceCallListResponse,
    VoiceCallRequest,
    VoiceCallResponse,
)

router = APIRouter(prefix="/voice", tags=["voice"])


@router.post("/call", response_model=VoiceCallResponse)
async def place_call(
    body: VoiceCallRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_operator)],
    caller: Annotated[PlaceVoiceCall, Depends(get_voice_caller)],
) -> VoiceCall:
    request_id = getattr(request.state, "request_id", None) or request_id_ctx.get() or "unknown"
    return await caller.execute(
        tenant_id=current_user.tenant_id.value,
        contract_id=body.contract_id,
        template=body.template,
        actor=current_user.email,
        request_id=str(request_id),
        now=datetime.now(UTC),
    )


@router.get("/calls", response_model=VoiceCallListResponse)
async def list_calls(
    current_user: Annotated[User, Depends(require_operator)],
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    voice_repo: Annotated[VoiceRepositoryPort, Depends(get_voice_repository)],
    contract_id: Annotated[UUID, Query()],
) -> VoiceCallListResponse:
    contract = contract_repo.get_by_id(current_user.tenant_id, contract_id)
    if contract is None:
        raise ResourceNotFoundError("contract not found")
    items = voice_repo.list_by_contract(contract.id)
    return VoiceCallListResponse(items=[VoiceCallResponse.model_validate(item) for item in items])
