"""Composition root: the ONLY place adapters are instantiated.

B1 skeleton carries Settings only. Each later stage registers its adapters
here (repositories, Kafka, Celery, LLM client, channel drivers...) — never
anywhere else. dispose() is where shutdown flushing/closing will happen.
"""

from dataclasses import dataclass

from backend.core.config import Settings
from backend.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class Container:
    settings: Settings

    async def dispose(self) -> None:
        """Shutdown hook (B1: no-op; later stages flush Kafka/close Redis/LLM)."""
        logger.info("container_disposed")


def build_container(settings: Settings) -> Container:
    return Container(settings=settings)
