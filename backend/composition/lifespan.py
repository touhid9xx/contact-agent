"""Single lifespan: build the Container, attach to app.state, run the Kafka
extraction consumer (unless disabled), dispose everything on shutdown."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import date
from typing import Any, cast
from uuid import UUID

from fastapi import FastAPI

from backend.application.use_cases.extract_fields import ExtractFields
from backend.application.use_cases.schedule_reminders import ScheduleReminders
from backend.composition.container import Container, build_container
from backend.core.config import Settings
from backend.core.logging import get_logger
from backend.domain.events import CONTRACT_INGESTED_TOPIC
from backend.infrastructure.external.apscheduler_scan import build_scheduler
from backend.infrastructure.external.kafka_consumer import (
    ConfluentContractConsumer,
    process_available,
)

logger = get_logger(__name__)


async def _consume_loop(container: Container, stop_event: asyncio.Event) -> None:
    settings = container.settings
    consumer = ConfluentContractConsumer(
        settings.kafka_bootstrap_servers,
        settings.kafka_consumer_group_id,
        CONTRACT_INGESTED_TOPIC,
    )
    extractor = ExtractFields(
        contract_repo=container.contract_repo,
        field_repo=container.field_repo,
        event_bus=container.event_bus,
        extractors=container.extractors,
        confidence_threshold=settings.extract_confidence_threshold,
        metrics=container.metrics,
    )

    def _handle(payload: dict[str, Any]) -> None:
        asyncio.run(
            extractor.execute(
                tenant_id=UUID(str(payload["tenant_id"])),
                contract_id=UUID(str(payload["contract_id"])),
            )
        )

    try:
        while not stop_event.is_set():
            try:
                handled = await asyncio.to_thread(process_available, consumer, _handle)
            except Exception as exc:
                logger.error("kafka_consume_loop_error", error_type=type(exc).__name__)
                await asyncio.sleep(2)
                continue
            if handled == 0:
                await asyncio.sleep(0.2)
    finally:
        consumer.close()


async def _run_scan(container: Container) -> None:
    scanner = ScheduleReminders(
        contract_repo=container.contract_repo,
        consent_repo=container.consent_repo,
        notification_repo=container.notification_repo,
    )
    summary = await scanner.execute(today=date.today())
    logger.info(
        "reminder_scan_complete",
        created=summary.created,
        skipped=summary.skipped,
        scanned=summary.contracts_scanned,
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = cast(Settings, app.state.settings)
    container = build_container(settings)
    app.state.container = container
    logger.info(
        "application_started",
        app_env=settings.app_env,
        llm_adapter=settings.llm_adapter,
        llm_model=settings.llm_model,
    )

    stop_event = asyncio.Event()
    consumer_task: asyncio.Task[None] | None = None
    if settings.kafka_consumer_enabled:
        consumer_task = asyncio.create_task(_consume_loop(container, stop_event))
        logger.info("kafka_consumer_started", topic=CONTRACT_INGESTED_TOPIC)

    scheduler = None
    if settings.scheduler_enabled:
        scheduler = build_scheduler(
            lambda: _run_scan(container),
            hour=settings.schedule_scan_hour_utc,
            minute=settings.schedule_scan_minute_utc,
        )
        scheduler.start()
        logger.info("scheduler_started", job="daily-reminder-scan")

    try:
        yield
    finally:
        if scheduler is not None:
            scheduler.shutdown(wait=False)
        stop_event.set()
        if consumer_task is not None:
            with suppress(TimeoutError):
                await asyncio.wait_for(consumer_task, timeout=10)
        await container.dispose()
        app.state.container = None
        logger.info("application_stopped")
