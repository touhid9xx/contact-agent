"""Shared fixtures.

B1: explicit test Settings (fake LLM) + lifespan-running client.
B2: SQLite session factory + fakeredis blacklist + dependency_overrides app
    (port getters overridden per FastAPI idiom; production wiring untouched).
"""

from collections.abc import Callable, Iterator

import pytest
from backend.composition.app_factory import create_app
from backend.core.config import Settings
from backend.infrastructure.external.redis_refresh_blacklist import RedisRefreshBlacklist
from backend.infrastructure.repositories.base import Base
from backend.infrastructure.repositories.sqlalchemy_user import SqlAlchemyUserRepository
from backend.interfaces.api.v1.routes_auth import limiter as auth_limiter
from backend.interfaces.deps import get_refresh_blacklist, get_user_repository
from fakeredis import FakeRedis
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture
def test_settings() -> Settings:
    # Explicit kwargs beat env/.env: adapter=fake bypasses the token fail-fast
    # even on machines where OPENCODE_API_TOKEN is unset.
    return Settings(
        _env_file=None,  # type: ignore[call-arg]  # pydantic-settings init kwarg, untyped upstream
        llm_adapter="fake",
        opencode_api_token=SecretStr("test-token-not-used"),
        kafka_consumer_enabled=False,
        scheduler_enabled=False,
        webhook_secret="test-webhook-secret",
    )


@pytest.fixture
def client(test_settings: Settings) -> Iterator[TestClient]:
    app = create_app(test_settings)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def session_factory() -> Callable[[], Session]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture
def auth_app(
    test_settings: Settings,
    session_factory: Callable[[], Session],
) -> FastAPI:
    auth_limiter.reset()
    app = create_app(test_settings)
    user_repo = SqlAlchemyUserRepository(session_factory)
    fake_blacklist = RedisRefreshBlacklist(FakeRedis(decode_responses=True))
    app.dependency_overrides[get_user_repository] = lambda: user_repo
    app.dependency_overrides[get_refresh_blacklist] = lambda: fake_blacklist
    return app


@pytest.fixture
def auth_client(auth_app: FastAPI) -> Iterator[TestClient]:
    with TestClient(auth_app) as test_client:
        yield test_client
