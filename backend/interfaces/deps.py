"""Dependency providers: read from app.state.container, NEVER construct.

The Container type is imported for typing only (TYPE_CHECKING). Concrete
adapters are built exclusively in composition/ (SPE); this module must never
import backend.infrastructure.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from fastapi import Request

if TYPE_CHECKING:
    from backend.composition.container import Container
    from backend.core.config import Settings


def get_container(request: Request) -> Container:
    container = getattr(request.app.state, "container", None)
    if container is None:
        raise RuntimeError("Container is not initialized; lifespan has not run")
    return cast("Container", container)


def get_settings(request: Request) -> Settings:
    return get_container(request).settings
