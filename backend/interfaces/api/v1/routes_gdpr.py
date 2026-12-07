"""GDPR routes (B11): export, erasure, retention run, DNC management."""

from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from backend.application.ports import DncPort
from backend.application.use_cases.gdpr import (
    EraseContract,
    ExportContractData,
    RetentionReport,
    RunRetention,
)
from backend.core.config import Settings
from backend.core.logging import request_id_ctx
from backend.domain.entities import User
from backend.interfaces.deps import (
    get_dnc_checker,
    get_erase_contract,
    get_export_contract_data,
    get_retention_runner,
    get_settings,
    require_admin,
    require_operator,
)
from backend.interfaces.schemas.gdpr import (
    DncAddRequest,
    DncAddResponse,
    DncListResponse,
    EraseResponse,
    RetentionReportResponse,
    RetentionRunRequest,
)

router = APIRouter(prefix="/gdpr", tags=["gdpr"])


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", None) or request_id_ctx.get() or "unknown")


@router.get("/contracts/{contract_id}/export")
async def export_contract(
    contract_id: UUID,
    current_user: Annotated[User, Depends(require_operator)],
    exporter: Annotated[ExportContractData, Depends(get_export_contract_data)],
) -> dict[str, Any]:
    return await exporter.execute(tenant_id=current_user.tenant_id.value, contract_id=contract_id)


@router.delete("/contracts/{contract_id}", response_model=EraseResponse)
async def erase_contract(
    contract_id: UUID,
    request: Request,
    current_user: Annotated[User, Depends(require_admin)],
    eraser: Annotated[EraseContract, Depends(get_erase_contract)],
) -> EraseResponse:
    erased_id = await eraser.execute(
        tenant_id=current_user.tenant_id.value,
        contract_id=contract_id,
        actor=current_user.email,
        request_id=_request_id(request),
    )
    return EraseResponse(contract_id=erased_id, erased=True)


@router.post("/retention/run", response_model=RetentionReportResponse)
async def run_retention(
    body: RetentionRunRequest,
    current_user: Annotated[User, Depends(require_admin)],
    runner: Annotated[RunRetention, Depends(get_retention_runner)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RetentionReport:
    return await runner.execute(
        today=date.today(),
        contract_days=settings.gdpr_retention_contract_days,
        notification_days=settings.gdpr_retention_notification_days,
        audit_days=settings.gdpr_retention_audit_days,
        dry_run=body.dry_run,
    )


@router.get("/dnc", response_model=DncListResponse)
async def list_dnc(
    current_user: Annotated[User, Depends(require_operator)],
    dnc: Annotated[DncPort, Depends(get_dnc_checker)],
) -> DncListResponse:
    items = dnc.list_blocked()
    return DncListResponse(items=items, total=len(items))


@router.post("/dnc", response_model=DncAddResponse)
async def add_dnc(
    body: DncAddRequest,
    current_user: Annotated[User, Depends(require_operator)],
    dnc: Annotated[DncPort, Depends(get_dnc_checker)],
) -> DncAddResponse:
    dnc.add(body.phone)
    return DncAddResponse(phone=body.phone, blocked=dnc.is_blocked(body.phone))
