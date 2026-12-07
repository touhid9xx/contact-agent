"""Celery app + periodic jobs (escalation scan hourly via beat).

Reminder scanning stays on APScheduler (lifespan, B7); Celery owns the
escalation sweep cadence. Tasks build a fresh container per invocation —
dev-appropriate; a long-lived worker container is a DOCKER-D concern.
"""

import asyncio
from datetime import date

from celery import Celery
from celery.schedules import crontab

from backend.core.config import Settings
from backend.core.logging import get_logger

logger = get_logger(__name__)


def make_celery_app(settings: Settings) -> Celery:
    app = Celery(
        "contract_agent",
        broker=settings.redis_queue_url,
        backend=settings.redis_queue_url,
    )
    app.conf.task_serializer = "json"
    app.conf.accept_content = ["json"]
    app.conf.timezone = "UTC"
    app.conf.beat_schedule = {
        "escalation-scan-hourly": {
            "task": "contract_agent.scan_escalations",
            "schedule": crontab(minute=0),
        },
    }

    @app.task(name="contract_agent.scan_escalations")  # type: ignore[misc]  # celery has no stubs
    def scan_escalations_task() -> dict[str, int]:
        from backend.application.use_cases.trigger_escalation import TriggerEscalations
        from backend.composition.container import build_container

        async def _run() -> dict[str, int]:
            container = build_container(settings)
            try:
                scanner = TriggerEscalations(
                    contract_repo=container.contract_repo,
                    notification_repo=container.notification_repo,
                    response_repo=container.response_repo,
                    escalation_repo=container.escalation_repo,
                    audit_repo=container.audit_repo,
                    event_bus=container.event_bus,
                    metrics=container.metrics,
                    response_window_days=settings.escalation_response_window_days,
                )
                summary = await scanner.execute(today=date.today())
                return {
                    "scanned": summary.scanned,
                    "created": summary.created,
                    "already_open": summary.already_open,
                }
            finally:
                await container.dispose()

        result = asyncio.run(_run())
        logger.info("escalation_scan_complete", **result)
        return result

    return app
