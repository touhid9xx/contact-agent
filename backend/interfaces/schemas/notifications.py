"""Notification request/response schemas (Pydantic v2)."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    contract_id: UUID
    template: str
    channel: str
    scheduled_date: date
    status: str
    sent_at: datetime | None
    version: int


class ScheduleRunResponse(BaseModel):
    contracts_scanned: int
    created: int
    skipped: int


class NotificationListResponse(BaseModel):
    items: list[NotificationResponse]
    total: int
    limit: int
    offset: int


class DailyNotificationStatsResponse(BaseModel):
    date: date
    sent: int
    failed: int
    skipped: int
