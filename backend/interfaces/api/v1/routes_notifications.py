"""Notification routes: manual schedule-run (operator) + dispatch send.

Dispatch executes synchronously in-request for the dev path (202 on
completion); Celery-backed async dispatch arrives with the B8 worker.
"""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from backend.application.ports import ContractRepositoryPort, NotificationRepositoryPort
from backend.application.use_cases.dispatch_notification import DispatchNotification
from backend.application.use_cases.schedule_reminders import ScheduleReminders
from backend.domain.entities import Notification, User
from backend.domain.exceptions import ResourceNotFoundError
from backend.interfaces.deps import (
    get_contract_repository,
    get_current_user,
    get_dispatch_notification,
    get_notification_repository,
    get_schedule_reminders,
    require_operator,
)
from backend.interfaces.schemas.notifications import NotificationResponse, ScheduleRunResponse

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationResponse])
async def list_notifications(
    contract_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    notification_repo: Annotated[NotificationRepositoryPort, Depends(get_notification_repository)],
) -> list[Notification]:
    contract = contract_repo.get_by_id(current_user.tenant_id, contract_id)
    if contract is None:
        raise ResourceNotFoundError("contract not found")
    return notification_repo.list_by_contract(contract_id)


@router.post("/schedule/run", response_model=ScheduleRunResponse)
async def run_schedule(
    current_user: Annotated[User, Depends(require_operator)],
    scanner: Annotated[ScheduleReminders, Depends(get_schedule_reminders)],
) -> ScheduleRunResponse:
    summary = await scanner.execute(today=date.today())
    return ScheduleRunResponse(
        contracts_scanned=summary.contracts_scanned,
        created=summary.created,
        skipped=summary.skipped,
    )


@router.post("/{notification_id}/send", response_model=NotificationResponse, status_code=202)
async def send_notification(
    notification_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    dispatch: Annotated[DispatchNotification, Depends(get_dispatch_notification)],
) -> Notification:
    return await dispatch.execute(
        tenant_id=current_user.tenant_id.value, notification_id=notification_id
    )
