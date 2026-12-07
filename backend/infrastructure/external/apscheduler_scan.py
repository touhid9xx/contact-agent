"""Daily reminder-scan scheduler (APScheduler, 03:00 UTC cron).

Never "sleep N days" — the job wakes daily, recomputes days_remaining from
contract end dates, and the scan's upsert keeps it idempotent (§10.6).
"""

from collections.abc import Awaitable, Callable

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger


def build_scheduler(
    job: Callable[[], Awaitable[None]],
    *,
    hour: int = 3,
    minute: int = 0,
) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")
    scheduler.add_job(
        job,
        trigger=CronTrigger(hour=hour, minute=minute, timezone="UTC"),
        id="daily-reminder-scan",
        replace_existing=True,
    )
    return scheduler
