"""Composition root: the ONLY place adapters are instantiated.

B1: Settings only. B2 adds: SQLAlchemy engine/session factory + user
repository, Argon2 hasher, JWT issuer, Redis refresh blacklist — all built
here and nowhere else. dispose() closes Redis + the engine pool.
"""

from dataclasses import dataclass
from typing import Any, cast

from redis import Redis
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.application.ports import (
    PasswordHasherPort,
    RefreshBlacklistPort,
    TokenIssuerPort,
    UserRepositoryPort,
)
from backend.core.config import Settings
from backend.core.logging import get_logger
from backend.infrastructure.external.argon2_password_hasher import Argon2PasswordHasher
from backend.infrastructure.external.jwt_token_issuer import JwtTokenIssuer
from backend.infrastructure.external.redis_refresh_blacklist import RedisRefreshBlacklist
from backend.infrastructure.repositories.sqlalchemy_user import SqlAlchemyUserRepository

logger = get_logger(__name__)


def _build_engine(settings: Settings) -> Engine:
    url = settings.database_url
    if url.startswith("sqlite"):
        # Shared in-memory DB across sessions (tests).
        return create_engine(
            url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    return create_engine(url, pool_pre_ping=True)


@dataclass
class Container:
    settings: Settings
    engine: Engine
    user_repo: UserRepositoryPort
    password_hasher: PasswordHasherPort
    token_issuer: TokenIssuerPort
    refresh_blacklist: RefreshBlacklistPort
    redis_client: Redis

    async def dispose(self) -> None:
        """Shutdown: close Redis client + engine pool (later stages add Kafka/Celery/LLM)."""
        # redis-py ships no stubs for close(); Any-cast keeps mypy strict clean.
        cast(Any, self.redis_client).close()
        self.engine.dispose()
        logger.info("container_disposed")


def build_container(settings: Settings) -> Container:
    engine = _build_engine(settings)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    redis_client = Redis.from_url(settings.redis_queue_url, decode_responses=True)
    return Container(
        settings=settings,
        engine=engine,
        user_repo=SqlAlchemyUserRepository(session_factory),
        password_hasher=Argon2PasswordHasher(),
        token_issuer=JwtTokenIssuer(
            secret_key=settings.jwt_secret_key,
            algorithm=settings.jwt_algorithm,
            access_expires_minutes=settings.jwt_access_token_expire_minutes,
            refresh_expires_days=settings.jwt_refresh_token_expire_days,
        ),
        refresh_blacklist=RedisRefreshBlacklist(redis_client),
        redis_client=redis_client,
    )
