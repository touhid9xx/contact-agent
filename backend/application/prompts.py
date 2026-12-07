"""Versioned prompts for the notification-channel agent (B9).

Prompt variants are immutable, version-named constants. Selection is
deterministic per (contract, template) via SHA-256 bucketing against the
configured A/B split (Settings.prompt_ab_split, default 0.0 = always v1),
so the same contract always gets the same variant without stored state.

Application-layer module: imports domain only (UUID typing).
"""

import hashlib
from dataclasses import dataclass
from uuid import UUID

_JSON_ONLY = (
    'Reply with JSON only, exactly: {"channel": "email" or "sms", '
    '"reasoning": "one short sentence"}. '
)

_RULES_V1 = (
    "You choose the notification channel for a contract-expiry reminder. "
    + _JSON_ONLY
    + "You must pick one of the consented channels listed by the user. "
    "Prefer email unless the timing or context favors SMS."
)

_RULES_V2 = (
    "You choose the notification channel for a contract-expiry reminder. "
    + _JSON_ONLY
    + "You must pick one of the consented channels listed by the user. "
    "Heuristics: long lead time (T-60) favors email; short lead time (T-14) "
    "favors SMS when consented; if the customer has responded before, "
    "prefer the channel they responded on most recently."
)


@dataclass(frozen=True, slots=True)
class PromptVariant:
    version: str
    system: str


PROMPT_V1 = PromptVariant(version="channel-v1", system=_RULES_V1)
PROMPT_V2 = PromptVariant(version="channel-v2", system=_RULES_V2)

_VARIANTS: tuple[PromptVariant, PromptVariant] = (PROMPT_V1, PROMPT_V2)


def select_prompt_variant(*, contract_id: UUID, template: str, ab_split: float) -> PromptVariant:
    """Deterministic A/B bucket: same (contract, template) -> same variant."""
    if ab_split <= 0.0:
        return PROMPT_V1
    if ab_split >= 1.0:
        return PROMPT_V2
    digest = hashlib.sha256(f"{contract_id}:{template}".encode()).digest()
    bucket = int.from_bytes(digest[:4], "big") % 10_000
    return PROMPT_V2 if bucket < ab_split * 10_000 else PROMPT_V1


def build_user_message(
    *,
    template: str,
    consented_channels: list[str],
    days_to_expiry: int | None,
    prior_responses: int,
) -> str:
    """Stable, parseable context block (the fake LLM adapter keys off it)."""
    return "\n".join(
        [
            f"template: {template}",
            f"consented_channels: {','.join(consented_channels)}",
            f"days_to_expiry: {days_to_expiry if days_to_expiry is not None else 'unknown'}",
            f"customer_prior_responses: {prior_responses}",
            "Choose the channel now. Reply JSON only.",
        ]
    )
