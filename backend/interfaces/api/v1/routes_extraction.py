"""Extraction routes: list fields, run extraction, review/patch one field."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from backend.application.ports import ContractRepositoryPort, FieldRepositoryPort
from backend.application.use_cases.extract_fields import ExtractFields
from backend.application.use_cases.review_field import ReviewField
from backend.core.logging import request_id_ctx
from backend.domain.entities import ExtractedField, User
from backend.domain.exceptions import ResourceNotFoundError
from backend.interfaces.deps import (
    get_contract_repository,
    get_current_user,
    get_extract_fields,
    get_field_repository,
    get_review_field,
)
from backend.interfaces.schemas.extraction import (
    ExtractedFieldResponse,
    ExtractionRunRequest,
    ExtractionRunResponse,
    FieldReviewRequest,
)

router = APIRouter(prefix="/extraction", tags=["extraction"])


@router.get("/fields", response_model=list[ExtractedFieldResponse])
async def list_fields(
    contract_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    field_repo: Annotated[FieldRepositoryPort, Depends(get_field_repository)],
) -> list[ExtractedField]:
    contract = contract_repo.get_by_id(current_user.tenant_id, contract_id)
    if contract is None:
        raise ResourceNotFoundError("contract not found")
    return field_repo.list_by_contract(contract_id)


@router.post("/run", response_model=ExtractionRunResponse)
async def run_extraction(
    payload: ExtractionRunRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    extractor: Annotated[ExtractFields, Depends(get_extract_fields)],
) -> ExtractionRunResponse:
    fields = await extractor.execute(
        tenant_id=current_user.tenant_id.value, contract_id=payload.contract_id
    )
    return ExtractionRunResponse(
        contract_id=payload.contract_id,
        fields_extracted=len(fields),
        needs_review_count=sum(1 for field in fields if field.needs_review),
    )


@router.patch("/fields/{field_id}", response_model=ExtractedFieldResponse)
async def review_field(
    field_id: UUID,
    payload: FieldReviewRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    reviewer: Annotated[ReviewField, Depends(get_review_field)],
) -> ExtractedField:
    request_id = getattr(request.state, "request_id", None) or request_id_ctx.get() or "unknown"
    return await reviewer.execute(
        tenant_id=current_user.tenant_id.value,
        field_id=field_id,
        expected_version=payload.version,
        new_value=payload.value,
        actor=current_user.email,
        request_id=str(request_id),
    )
