"""Notification routes: list (tenant-wide or per-contract), daily stats,
manual schedule-run (operator), dispatch send.

Dispatch executes synchronously in-request for the dev path (202 on
completion); Celery-backed async dispatch arrives with the B8 worker.
"""

from datetime import date, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from backend.application.ports import ContractRepositoryPort, NotificationRepositoryPort
from backend.application.use_cases.dispatch_notification import DispatchNotification
from backend.application.use_cases.schedule_reminders import ScheduleReminders
from backend.domain.entities import Notification, User
from backend.domain.exceptions import ResourceNotFoundError
from backend.domain.value_objects import NotificationStatus
from backend.interfaces.deps import (
    get_contract_repository,
    get_current_user,
    get_dispatch_notification,
    get_notification_repository,
    get_schedule_reminders,
    require_operator,
)
from backend.interfaces.schemas.notifications import (
    DailyNotificationStatsResponse,
    NotificationListResponse,
    NotificationResponse,
    ScheduleRunResponse,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=NotificationListResponse)
async def list_notifications(
    current_user: Annotated[User, Depends(get_current_user)],
    notification_repo: Annotated[NotificationRepositoryPort, Depends(get_notification_repository)],
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    contract_id: Annotated[UUID | None, Query()] = None,
    status: Annotated[NotificationStatus | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> NotificationListResponse:
    tenant_id = current_user.tenant_id
    if contract_id is not None:
        contract = contract_repo.get_by_id(tenant_id, contract_id)
        if contract is None:
            raise ResourceNotFoundError("contract not found")
        items = notification_repo.list_by_contract(contract_id)
        if status is not None:
            items = [item for item in items if item.status is status]
        total = len(items)
        page = items[offset : offset + limit]
        return NotificationListResponse(
            items=[NotificationResponse.model_validate(item) for item in page],
            total=total,
            limit=limit,
            offset=offset,
        )
    items = notification_repo.list_by_tenant(tenant_id, status=status, limit=limit, offset=offset)
    total = notification_repo.count_by_tenant(tenant_id, status=status)
    return NotificationListResponse(
        items=[NotificationResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/stats/daily", response_model=list[DailyNotificationStatsResponse])
async def daily_stats(
    current_user: Annotated[User, Depends(require_operator)],
    notification_repo: Annotated[NotificationRepositoryPort, Depends(get_notification_repository)],
    days: Annotated[int, Query(ge=1, le=90)] = 30,
) -> list[DailyNotificationStatsResponse]:
    today = date.today()
    since = today - timedelta(days=days - 1)
    rows = notification_repo.daily_counts(current_user.tenant_id, since=since)
    counts: dict[tuple[date, str], int] = {(day, status): count for day, status, count in rows}
    return [
        DailyNotificationStatsResponse(
            date=since + timedelta(days=index),
            sent=counts.get((since + timedelta(days=index), "sent"), 0),
            failed=counts.get((since + timedelta(days=index), "failed"), 0),
            skipped=counts.get((since + timedelta(days=index), "skipped"), 0),
        )
        for index in range(days)
    ]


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
