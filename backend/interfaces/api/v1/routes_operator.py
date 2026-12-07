"""Operator review queue routes (require_operator role: admin|operator).

Queue = contracts in NEEDS_REVIEW for the caller's tenant. Claim bumps the
contract version atomically (optimistic CAS — loser of a race gets 409).
Approve requires zero fields still flagged; reject re-flags every field.
Every action writes an audit_log row; approve/reject emit operator.reviewed.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from backend.application.ports import ContractRepositoryPort, FieldRepositoryPort
from backend.application.use_cases.approve_extraction import ApproveExtraction, ClaimContract
from backend.application.use_cases.reject_extraction import RejectExtraction
from backend.core.logging import request_id_ctx
from backend.domain.entities import Contract, User
from backend.domain.exceptions import ResourceNotFoundError
from backend.domain.value_objects import ContractStatus
from backend.interfaces.deps import (
    get_approve_extraction,
    get_claim_contract,
    get_contract_repository,
    get_field_repository,
    get_reject_extraction,
    require_operator,
)
from backend.interfaces.schemas.contracts import ContractResponse
from backend.interfaces.schemas.extraction import ExtractedFieldResponse
from backend.interfaces.schemas.operator import (
    ClaimRequest,
    OperatorContractDetailResponse,
    QueueResponse,
    RejectRequest,
    VersionedContractRequest,
)

router = APIRouter(prefix="/operator", tags=["operator"])


def _request_id(request: Request) -> str:
    from_state = getattr(request.state, "request_id", None)
    if isinstance(from_state, str) and from_state:
        return from_state
    return request_id_ctx.get() or "unknown"


@router.get("/queue", response_model=QueueResponse)
async def list_queue(
    current_user: Annotated[User, Depends(require_operator)],
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> QueueResponse:
    tenant_id = current_user.tenant_id
    items = contract_repo.list_by_tenant(
        tenant_id, status=ContractStatus.NEEDS_REVIEW, limit=limit, offset=offset
    )
    total = contract_repo.count_by_tenant(tenant_id, status=ContractStatus.NEEDS_REVIEW)
    return QueueResponse(
        items=[ContractResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/contracts/{contract_id}", response_model=OperatorContractDetailResponse)
async def get_operator_contract(
    contract_id: UUID,
    current_user: Annotated[User, Depends(require_operator)],
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    field_repo: Annotated[FieldRepositoryPort, Depends(get_field_repository)],
) -> OperatorContractDetailResponse:
    contract = contract_repo.get_by_id(current_user.tenant_id, contract_id)
    if contract is None:
        raise ResourceNotFoundError("contract not found")
    fields = field_repo.list_by_contract(contract_id)
    return OperatorContractDetailResponse(
        contract=ContractResponse.model_validate(contract),
        fields=[ExtractedFieldResponse.model_validate(field) for field in fields],
    )


@router.post("/queue/claim", response_model=ContractResponse)
async def claim_contract(
    payload: ClaimRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_operator)],
    claimer: Annotated[ClaimContract, Depends(get_claim_contract)],
) -> Contract:
    return await claimer.execute(
        tenant_id=current_user.tenant_id.value,
        contract_id=payload.contract_id,
        expected_version=payload.version,
        actor=current_user.email,
        request_id=_request_id(request),
    )


@router.patch("/contracts/{contract_id}/approve", response_model=ContractResponse)
async def approve_contract(
    contract_id: UUID,
    payload: VersionedContractRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_operator)],
    approver: Annotated[ApproveExtraction, Depends(get_approve_extraction)],
) -> Contract:
    return await approver.execute(
        tenant_id=current_user.tenant_id.value,
        contract_id=contract_id,
        expected_version=payload.version,
        actor=current_user.email,
        request_id=_request_id(request),
    )


@router.patch("/contracts/{contract_id}/reject", response_model=ContractResponse)
async def reject_contract(
    contract_id: UUID,
    payload: RejectRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_operator)],
    rejecter: Annotated[RejectExtraction, Depends(get_reject_extraction)],
) -> Contract:
    return await rejecter.execute(
        tenant_id=current_user.tenant_id.value,
        contract_id=contract_id,
        expected_version=payload.version,
        reason=payload.reason,
        actor=current_user.email,
        request_id=_request_id(request),
    )
