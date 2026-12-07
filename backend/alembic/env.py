"""Alembic environment: URL from Settings (DATABASE_URL[_OVERRIDE] or POSTGRES_*).

Runs from repo root (`python -m alembic -c backend/alembic.ini upgrade head`)
or from backend/ (`python -m alembic upgrade head`). LLM token is never
required for migrations (adapter forced to "fake" here).
"""

import os
import sys
from logging.config import fileConfig
from pathlib import Path

from pydantic import SecretStr
from sqlalchemy import engine_from_config, pool

from alembic import context

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from backend.core.config import Settings  # noqa: E402
from backend.infrastructure.repositories import sqlalchemy_user as _user_model  # noqa: E402,F401
from backend.infrastructure.repositories.base import Base  # noqa: E402

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

_database_url_override = (
    os.environ.get("DATABASE_URL_OVERRIDE") or os.environ.get("DATABASE_URL") or ""
)
_settings = Settings(
    _env_file=None,  # type: ignore[call-arg]  # pydantic-settings init kwarg, untyped upstream
    llm_adapter="fake",
    opencode_api_token=SecretStr(""),
    database_url_override=_database_url_override,
)
config.set_main_option("sqlalchemy.url", _settings.database_url)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
