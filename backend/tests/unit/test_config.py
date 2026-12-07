"""Settings fail-fast + database_url derivation (B2 additions)."""

import pytest
from backend.core.config import Settings
from pydantic import SecretStr, ValidationError


def test_opencode_without_token_refuses_to_start() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            llm_adapter="opencode",
            opencode_api_token=SecretStr(""),
        )


def test_fake_adapter_without_token_is_allowed() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_adapter="fake",
        opencode_api_token=SecretStr(""),
    )
    assert settings.llm_adapter == "fake"


def test_database_url_defaults_to_postgres_with_quoted_password() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_adapter="fake",
        postgres_password="p@ss:word",
    )
    assert settings.database_url.startswith("postgresql+psycopg://contract_agent:")
    assert "p%40ss%3Aword" in settings.database_url
    assert settings.database_url.endswith("@localhost:5432/contract_agent")


def test_database_url_override_wins() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_adapter="fake",
        database_url_override="sqlite:///:memory:",
    )
    assert settings.database_url == "sqlite:///:memory:"


def test_cors_origins_comma_split_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000, http://localhost:3001")
    settings = Settings(_env_file=None, llm_adapter="fake")  # type: ignore[call-arg]
    assert settings.cors_origin_list == ["http://localhost:3000", "http://localhost:3001"]
