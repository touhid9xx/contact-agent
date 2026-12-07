"""Single lifespan: build the Container, attach to app.state, dispose on shutdown."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import cast

from fastapi import FastAPI

from backend.composition.container import build_container
from backend.core.config import Settings
from backend.core.logging import get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = cast(Settings, app.state.settings)
    app.state.container = build_container(settings)
    logger.info(
        "application_started",
        app_env=settings.app_env,
        llm_adapter=settings.llm_adapter,
        llm_model=settings.llm_model,
    )
    try:
        yield
    finally:
        await app.state.container.dispose()
        app.state.container = None
        logger.info("application_stopped")
