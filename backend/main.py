"""Uvicorn entry point: `uvicorn backend.main:app` from the repo root.

Settings are built once here (fail-fast on missing OPENCODE_API_TOKEN when
LLM_ADAPTER=opencode) and handed to the composition app factory.
"""

from backend.composition.app_factory import create_app
from backend.core.config import get_settings

settings = get_settings()
app = create_app(settings)
