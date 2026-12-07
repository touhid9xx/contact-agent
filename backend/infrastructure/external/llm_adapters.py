"""LLM adapters (B9): OpenCode chat-completions + deterministic fake.

OpenCodeLlmAdapter speaks the OpenAI-compatible endpoint configured in
Settings (llm_base_url + llm_model + OPENCODE_API_TOKEN). All transport,
HTTP, and payload problems surface as domain LlmError so the use case's
fallback policy stays adapter-agnostic. The fake adapter never touches the
network: it reads the consented_channels line from the user prompt and
replies with a deterministic JSON decision (email if offered, else sms).
"""

import json
import re

import httpx

from backend.application.ports import LlmCompletion
from backend.core.config import Settings
from backend.core.logging import get_logger
from backend.domain.exceptions import LlmError

logger = get_logger(__name__)

_CONSENTED_RE = re.compile(r"consented_channels:\s*([a-z,]+)")


class FakeLlmAdapter:
    """Dev/test adapter: no network, deterministic JSON decision."""

    model = "fake"
    base_url = "fake://local"
    temperature = 0.0

    def complete(self, *, system: str, user: str) -> LlmCompletion:
        match = _CONSENTED_RE.search(user)
        offered = match.group(1).split(",") if match else []
        channel = "email" if "email" in offered else "sms" if "sms" in offered else "email"
        return LlmCompletion(
            text=json.dumps({"channel": channel, "reasoning": "fake adapter deterministic choice"}),
            model=self.model,
            base_url=self.base_url,
            temperature=self.temperature,
        )


class OpenCodeLlmAdapter:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        temperature: float = 0.0,
        timeout_seconds: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._temperature = temperature
        self._timeout_seconds = timeout_seconds
        self._transport = transport

    def complete(self, *, system: str, user: str) -> LlmCompletion:
        url = f"{self._base_url}/chat/completions"
        payload = {
            "model": self._model,
            "temperature": self._temperature,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        try:
            with httpx.Client(transport=self._transport, timeout=self._timeout_seconds) as client:
                response = client.post(url, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            raise LlmError(f"llm request failed: {exc}") from exc
        if response.status_code != 200:
            raise LlmError(f"llm http {response.status_code}")
        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise LlmError("llm malformed response payload") from exc
        if not isinstance(content, str) or not content.strip():
            raise LlmError("llm malformed response payload")
        return LlmCompletion(
            text=content,
            model=self._model,
            base_url=self._base_url,
            temperature=self._temperature,
        )


def build_llm_adapter(settings: Settings) -> FakeLlmAdapter | OpenCodeLlmAdapter:
    """Composition factory: settings.llm_adapter selects the adapter."""
    if settings.llm_adapter == "fake":
        return FakeLlmAdapter()
    return OpenCodeLlmAdapter(
        base_url=settings.llm_base_url,
        api_key=settings.opencode_api_token.get_secret_value(),
        model=settings.llm_model,
    )
