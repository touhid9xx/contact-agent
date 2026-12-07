"""Contract routes: upload (multipart), ingest (JSON), list, detail, soft-delete.

Tenant + actor always come from the JWT (get_current_user) — never the body.
Unlike login, the upload limiter shares routes_auth's module limiter (reset
in test fixtures; see agent.md §8.15 for the import-time limit-string note).
"""

import os
from dataclasses import replace
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile

from backend.application.ports import ContractRepositoryPort
from backend.application.use_cases.ingest_contract import IngestContract
from backend.application.use_cases.upload_contract import UploadContract
from backend.domain.entities import Contract, User
from backend.domain.exceptions import ResourceNotFoundError
from backend.domain.value_objects import ContractStatus
from backend.interfaces.api.v1.routes_auth import limiter
from backend.interfaces.deps import (
    get_contract_repository,
    get_current_user,
    get_ingest_contract,
    get_upload_contract,
)
from backend.interfaces.schemas.contracts import (
    ContractListResponse,
    ContractResponse,
    IngestRequest,
)

router = APIRouter(prefix="/contracts", tags=["contracts"])

_UPLOAD_LIMIT = os.environ.get("RATE_LIMIT_UPLOAD", "10/minute")


@router.post("/upload", response_model=ContractResponse, status_code=201)
@limiter.limit(_UPLOAD_LIMIT)
async def upload_contract(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    uploader: Annotated[UploadContract, Depends(get_upload_contract)],
    file: Annotated[UploadFile, File()],
) -> Contract:
    content = await file.read()
    return await uploader.execute(
        tenant_id=current_user.tenant_id.value,
        uploaded_by=current_user.id,
        filename=file.filename or "contract.pdf",
        content=content,
    )


@router.post("/ingest", response_model=ContractResponse, status_code=202)
async def ingest_contract(
    payload: IngestRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    ingest: Annotated[IngestContract, Depends(get_ingest_contract)],
) -> Contract:
    return await ingest.execute(
        tenant_id=current_user.tenant_id.value,
        uploaded_by=current_user.id,
        contract_reference=payload.contract_reference,
        start_date=payload.start_date,
        end_date=payload.end_date,
    )


@router.get("", response_model=ContractListResponse)
async def list_contracts(
    current_user: Annotated[User, Depends(get_current_user)],
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    status: Annotated[ContractStatus | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ContractListResponse:
    tenant_id = current_user.tenant_id
    items = contract_repo.list_by_tenant(tenant_id, status=status, limit=limit, offset=offset)
    total = contract_repo.count_by_tenant(tenant_id, status=status)
    return ContractListResponse(
        items=[ContractResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{contract_id}", response_model=ContractResponse)
async def get_contract(
    contract_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
) -> Contract:
    contract = contract_repo.get_by_id(current_user.tenant_id, contract_id)
    if contract is None:
        raise ResourceNotFoundError("contract not found")
    return contract


@router.delete("/{contract_id}", response_model=ContractResponse)
async def delete_contract(
    contract_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
) -> Contract:
    contract = contract_repo.get_by_id(current_user.tenant_id, contract_id)
    if contract is None:
        raise ResourceNotFoundError("contract not found")
    deleted = replace(contract, status=ContractStatus.DELETED, updated_at=datetime.now(UTC))
    return contract_repo.update(deleted)
