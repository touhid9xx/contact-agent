"""Daily reminder scan: T-60/T-30/T-14 notifications for active contracts.

Idempotent via the notification unique key (contract_id, template,
scheduled_date) + repository upsert — re-running the scan any number of
times on the same day creates no duplicates. Contracts without an extracted
end_date, outside the threshold windows, or without active email consent are
skipped (never notified blindly).
"""

from dataclasses import dataclass
from datetime import date
from uuid import uuid4

from backend.application.ports import (
    ConsentRepositoryPort,
    ContractRepositoryPort,
    NotificationRepositoryPort,
)
from backend.domain.entities import Notification
from backend.domain.value_objects import Channel, ContractStatus, NotificationStatus

THRESHOLD_DAYS = (60, 30, 14)
_SCAN_PAGE_SIZE = 500


@dataclass(frozen=True, slots=True)
class ScheduleSummary:
    contracts_scanned: int
    created: int
    skipped: int


class ScheduleReminders:
    def __init__(
        self,
        contract_repo: ContractRepositoryPort,
        consent_repo: ConsentRepositoryPort,
        notification_repo: NotificationRepositoryPort,
    ) -> None:
        self._contract_repo = contract_repo
        self._consent_repo = consent_repo
        self._notification_repo = notification_repo

    async def execute(self, *, today: date) -> ScheduleSummary:
        scanned = 0
        created = 0
        skipped = 0
        for status in (ContractStatus.SCHEDULED, ContractStatus.NOTIFIED):
            offset = 0
            while True:
                contracts = self._contract_repo.list_by_status(
                    status, limit=_SCAN_PAGE_SIZE, offset=offset
                )
                if not contracts:
                    break
                for contract in contracts:
                    scanned += 1
                    if contract.end_date is None:
                        skipped += 1
                        continue
                    days_remaining = (contract.end_date - today).days
                    if days_remaining not in THRESHOLD_DAYS:
                        skipped += 1
                        continue
                    if self._consent_repo.get_active(contract.id, Channel.EMAIL) is None:
                        skipped += 1
                        continue
                    notification = Notification(
                        id=uuid4(),
                        contract_id=contract.id,
                        template=f"T-{days_remaining}",
                        channel=Channel.EMAIL,
                        scheduled_date=today,
                        status=NotificationStatus.SCHEDULED,
                        sent_at=None,
                        version=1,
                    )
                    stored = self._notification_repo.upsert(notification)
                    if stored.id == notification.id:
                        created += 1
                    else:
                        skipped += 1
                if len(contracts) < _SCAN_PAGE_SIZE:
                    break
                offset += _SCAN_PAGE_SIZE
        return ScheduleSummary(contracts_scanned=scanned, created=created, skipped=skipped)
