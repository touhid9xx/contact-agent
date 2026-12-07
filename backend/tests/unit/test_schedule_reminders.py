"""ScheduleReminders: T-60/T-30/T-14 creation, idempotency, consent gating."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from backend.application.use_cases.schedule_reminders import ScheduleReminders
from backend.domain.entities import Contract, Notification
from backend.domain.value_objects import Channel, ContractStatus, NotificationStatus, TenantId

TODAY = date(2026, 12, 7)
TENANT = TenantId(uuid4())
NOW = datetime(2026, 12, 7, 12, tzinfo=UTC)


class FakeContractRepo:
    def __init__(self, contracts: list[Contract]) -> None:
        self._contracts = contracts

    def list_by_status(
        self, status: ContractStatus, *, limit: int = 100, offset: int = 0
    ) -> list[Contract]:
        matched = [c for c in self._contracts if c.status is status]
        return matched[offset : offset + limit]


class FakeConsentRepo:
    def __init__(self, active: set[tuple[UUID, Channel]]) -> None:
        self._active = active

    def get_active(self, contract_id: UUID, channel: Channel) -> object | None:
        return object() if (contract_id, channel) in self._active else None


class FakeNotificationRepo:
    def __init__(self) -> None:
        self.by_key: dict[tuple[UUID, str, date], Notification] = {}

    def upsert(self, notification: Notification) -> Notification:
        key = (notification.contract_id, notification.template, notification.scheduled_date)
        existing = self.by_key.get(key)
        if existing is not None:
            return existing
        self.by_key[key] = notification
        return notification


def _contract(
    *, days_from_today: int | None, status: ContractStatus = ContractStatus.SCHEDULED
) -> Contract:
    end = TODAY + timedelta(days=days_from_today) if days_from_today is not None else None
    return Contract(
        id=uuid4(),
        tenant_id=TENANT,
        uploaded_by=uuid4(),
        status=status,
        pdf_sha256="a" * 64,
        pdf_path="./x.pdf",
        start_date=None,
        end_date=end,
        version=1,
        created_at=NOW,
        updated_at=NOW,
    )


def _stack(
    contracts: list[Contract], consented: set[UUID]
) -> tuple[ScheduleReminders, FakeNotificationRepo]:
    notification_repo = FakeNotificationRepo()
    scanner = ScheduleReminders(
        contract_repo=FakeContractRepo(contracts),  # type: ignore[arg-type]
        consent_repo=FakeConsentRepo({(cid, Channel.EMAIL) for cid in consented}),  # type: ignore[arg-type]
        notification_repo=notification_repo,  # type: ignore[arg-type]
    )
    return scanner, notification_repo


@pytest.mark.asyncio
async def test_creates_t60_t30_t14_notifications() -> None:
    c60 = _contract(days_from_today=60)
    c30 = _contract(days_from_today=30)
    c14 = _contract(days_from_today=14)
    scanner, repo = _stack([c60, c30, c14], {c60.id, c30.id, c14.id})

    summary = await scanner.execute(today=TODAY)

    assert summary.created == 3
    assert summary.contracts_scanned == 3
    assert summary.skipped == 0
    templates = {n.template for n in repo.by_key.values()}
    assert templates == {"T-60", "T-30", "T-14"}
    assert all(n.channel is Channel.EMAIL for n in repo.by_key.values())
    assert all(n.status is NotificationStatus.SCHEDULED for n in repo.by_key.values())


@pytest.mark.asyncio
async def test_rerun_creates_no_duplicates() -> None:
    c30 = _contract(days_from_today=30)
    scanner, repo = _stack([c30], {c30.id})

    first = await scanner.execute(today=TODAY)
    second = await scanner.execute(today=TODAY)

    assert first.created == 1
    assert second.created == 0
    assert second.skipped == 1
    assert len(repo.by_key) == 1

    # Replaced-contract sanity: upsert returned the ORIGINAL row id on rerun.
    assert next(iter(repo.by_key.values())).contract_id == c30.id


@pytest.mark.asyncio
async def test_revoked_consent_and_missing_end_date_skip() -> None:
    no_consent = _contract(days_from_today=30)
    no_end = _contract(days_from_today=None)
    too_far = _contract(days_from_today=59)
    scanner, repo = _stack([no_consent, no_end, too_far], set())

    summary = await scanner.execute(today=TODAY)

    assert summary.created == 0
    assert summary.skipped == 3
    assert repo.by_key == {}


@pytest.mark.asyncio
async def test_notified_status_contracts_are_scanned_too() -> None:
    contract = replace(_contract(days_from_today=14), status=ContractStatus.NOTIFIED)
    scanner, repo = _stack([contract], {contract.id})

    summary = await scanner.execute(today=TODAY)

    assert summary.created == 1
    assert len(repo.by_key) == 1
