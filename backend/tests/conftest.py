"""Shared fixtures: explicit test Settings (fake LLM) + lifespan-running client."""

from collections.abc import Iterator

import pytest
from backend.composition.app_factory import create_app
from backend.core.config import Settings
from fastapi.testclient import TestClient
from pydantic import SecretStr


@pytest.fixture
def test_settings() -> Settings:
    # Explicit kwargs beat env/.env: adapter=fake bypasses the token fail-fast
    # even on machines where OPENCODE_API_TOKEN is unset.
    return Settings(
        _env_file=None,  # type: ignore[call-arg]  # pydantic-settings init kwarg, untyped upstream
        llm_adapter="fake",
        opencode_api_token=SecretStr("test-token-not-used"),
    )


@pytest.fixture
def client(test_settings: Settings) -> Iterator[TestClient]:
    app = create_app(test_settings)
    with TestClient(app) as test_client:
        yield test_client
