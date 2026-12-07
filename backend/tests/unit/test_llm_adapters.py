"""LLM adapters: fake determinism + OpenCode HTTP via MockTransport."""

import json
from typing import Any

import httpx
import pytest
from backend.core.config import Settings
from backend.domain.exceptions import LlmError
from backend.infrastructure.external.llm_adapters import (
    FakeLlmAdapter,
    OpenCodeLlmAdapter,
    build_llm_adapter,
)
from pydantic import SecretStr


def test_fake_adapter_prefers_email_when_offered() -> None:
    adapter = FakeLlmAdapter()
    completion = adapter.complete(system="s", user="template: T-14\nconsented_channels: email,sms")
    payload = json.loads(completion.text)
    assert payload["channel"] == "email"
    assert completion.model == "fake"
    assert completion.base_url == "fake://local"


def test_fake_adapter_uses_sms_when_only_sms_offered() -> None:
    adapter = FakeLlmAdapter()
    completion = adapter.complete(system="s", user="consented_channels: sms")
    assert json.loads(completion.text)["channel"] == "sms"


def _opencode(handler: Any) -> OpenCodeLlmAdapter:
    return OpenCodeLlmAdapter(
        base_url="https://opencode.ai/inference/openai/v1",
        api_key="test-token",
        model="deepseek-v4.1-flash-free",
        transport=httpx.MockTransport(handler),
    )


def test_opencode_adapter_posts_chat_completion() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("Authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": json.dumps({"channel": "sms", "reasoning": "urgent"})}}
                ]
            },
        )

    completion = _opencode(handler).complete(system="sys", user="usr")

    assert seen["url"] == "https://opencode.ai/inference/openai/v1/chat/completions"
    assert seen["auth"] == "Bearer test-token"
    assert seen["body"]["model"] == "deepseek-v4.1-flash-free"
    assert seen["body"]["messages"] == [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "usr"},
    ]
    assert json.loads(completion.text)["channel"] == "sms"
    assert completion.model == "deepseek-v4.1-flash-free"


def test_opencode_adapter_http_error_raises_llm_error() -> None:
    adapter = _opencode(lambda request: httpx.Response(503, json={"error": "down"}))
    with pytest.raises(LlmError):
        adapter.complete(system="s", user="u")


def test_opencode_adapter_transport_error_raises_llm_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    adapter = _opencode(handler)
    with pytest.raises(LlmError):
        adapter.complete(system="s", user="u")


def test_opencode_adapter_malformed_payload_raises_llm_error() -> None:
    adapter = _opencode(lambda request: httpx.Response(200, json={"nope": True}))
    with pytest.raises(LlmError):
        adapter.complete(system="s", user="u")


def test_build_llm_adapter_selects_by_settings() -> None:
    fake_settings = Settings(_env_file=None, llm_adapter="fake")  # type: ignore[call-arg]
    assert isinstance(build_llm_adapter(fake_settings), FakeLlmAdapter)

    real_settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        llm_adapter="opencode",
        opencode_api_token=SecretStr("tok"),
    )
    assert isinstance(build_llm_adapter(real_settings), OpenCodeLlmAdapter)
