"""Twelve-factor settings.

Every env var used anywhere in the backend is declared HERE first, loaded
once via pydantic-settings. `.env` is resolved relative to the repo root
(parents[2] of this file) so behavior does not depend on the caller's cwd.
"""

from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[2]
_ENV_FILE = _REPO_ROOT / ".env"

_ALLOWED_LLM_ADAPTERS = frozenset({"opencode", "fake"})


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- App ---
    app_name: str = "contract-agent"
    app_env: str = "dev"
    app_debug: bool = False
    api_v1_prefix: str = "/api/v1"
    # Raw comma-separated env value; see cors_origin_list property. A list[str]
    # field would make pydantic-settings JSON-parse the env var and crash on
    # the documented comma form (proven in B2 pre-check).
    cors_origins: str = "http://localhost:3000"

    # --- JWT (completed in B2) ---
    jwt_secret_key: str = "dev-only-change-me"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 15
    jwt_refresh_token_expire_days: int = 7

    # --- Postgres ---
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "contract_agent"
    postgres_password: str = "change-me-dev-password"
    postgres_database: str = "contract_agent"
    # Full DSN override (tests/Alembic: sqlite). Env: DATABASE_URL_OVERRIDE.
    database_url_override: str = ""

    # --- Redis (db 0 cache, db 1 Celery results) ---
    redis_cache_url: str = "redis://localhost:6379/0"
    redis_queue_url: str = "redis://localhost:6379/1"

    # --- Kafka ---
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_client_id: str = "contract-agent"
    kafka_consumer_enabled: bool = True
    kafka_consumer_group_id: str = "contract-agent-extraction"

    # --- MLflow ---
    mlflow_tracking_uri: str = "http://localhost:5000"

    # --- Extraction / scheduling / escalation ---
    extract_confidence_threshold: float = 0.8
    schedule_scan_hour_utc: int = 3
    schedule_scan_minute_utc: int = 0
    escalation_response_window_days: int = 14
    prompt_ab_split: float = 0.0

    # --- Channels ---
    sms_provider: str = "textbee"
    textbee_base_url: str = "http://localhost:8080"
    textbee_api_key: str = ""
    scheduler_enabled: bool = True
    email_host: str = "localhost"
    email_port: int = 2525
    email_from: str = "noreply@contract-agent.local"
    email_use_tls: bool = False
    email_username: str = ""
    email_password: str = ""
    voice_provider: str = "pyvoip"
    voice_mock: bool = True
    voice_window_start_hour: int = 8
    voice_window_end_hour: int = 21

    # --- Security / compliance ---
    encryption_key: str = ""
    tenant_header: str = "X-Tenant-Id"
    rate_limit_login: str = "5/minute"
    rate_limit_upload: str = "10/minute"
    rate_limit_webhook: str = "100/minute"
    dnc_api_url: str = ""
    dnc_csv_path: str = "./data/dnc.csv"
    gdpr_retention_contract_days: int = 2555
    gdpr_retention_audit_days: int = 730
    gdpr_retention_notification_days: int = 365

    # --- Uploads / scanning (B4) ---
    data_dir: str = "./data"
    skip_virus_scan: bool = True
    upload_max_bytes: int = 10485760

    webhook_secret: str = ""

    # --- LLM (OpenCode, OpenAI-compatible; adapter lands in B9) ---
    opencode_api_token: SecretStr = SecretStr("")
    llm_model: str = "deepseek-v4.1-flash-free"
    llm_base_url: str = "https://opencode.ai/inference/openai/v1"
    llm_adapter: str = "opencode"

    @model_validator(mode="after")
    def _validate_llm_config(self) -> "Settings":
        adapter = self.llm_adapter.strip().lower()
        if adapter not in _ALLOWED_LLM_ADAPTERS:
            raise ValueError(
                f"LLM_ADAPTER must be one of {sorted(_ALLOWED_LLM_ADAPTERS)}, "
                f"got {self.llm_adapter!r}"
            )
        self.llm_adapter = adapter
        if adapter == "opencode" and not self.opencode_api_token.get_secret_value():
            raise ValueError(
                "OPENCODE_API_TOKEN is required when LLM_ADAPTER='opencode'. "
                "Set the token or use LLM_ADAPTER='fake' for local skeleton/dev work."
            )
        if not 0.0 <= self.prompt_ab_split <= 1.0:
            raise ValueError(f"PROMPT_AB_SPLIT must be within [0, 1], got {self.prompt_ab_split}")
        if self.encryption_key:
            from cryptography.fernet import Fernet

            try:
                Fernet(self.encryption_key.encode("utf-8"))
            except ValueError as exc:
                raise ValueError(
                    "ENCRYPTION_KEY is not a valid Fernet key "
                    "(generate one with Fernet.generate_key())"
                ) from exc
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def database_url(self) -> str:
        """SQLAlchemy DSN: DATABASE_URL_OVERRIDE wins, else Postgres from POSTGRES_*."""
        if self.database_url_override:
            return self.database_url_override
        password = quote(self.postgres_password, safe="")
        return (
            f"postgresql+psycopg://{self.postgres_user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_database}"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Process-wide settings for the uvicorn entry point (backend/main.py).

    Tests and the app factory take an explicit Settings instance instead.
    """
    return Settings()
