"""Agent channel decision: LLM picks, consent validates, fallback saves.

The LLM (OpenCode endpoint via LlmPort) chooses the reminder channel from
the customer's ACTIVE consents (email/sms only — voice sender lands in B10).
Any failure — transport, malformed JSON, unconsented/invalid channel —
degrades to the deterministic fallback policy (email if consented, else
SMS, else email) and is still persisted as an AgentDecision with
outcome="fallback". A decision call therefore never 500s on LLM trouble.
Every decision audits and emits agent.decision.
"""

import json
from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

from backend.application.ports import (
    AuditRepositoryPort,
    ConsentRepositoryPort,
    ContractRepositoryPort,
    DecisionRepositoryPort,
    EventBusPort,
    LlmPort,
    MetricsPort,
    MlflowPort,
    ResponseRepositoryPort,
)
from backend.application.prompts import build_user_message, select_prompt_variant
from backend.domain.entities import AgentDecision, AuditLog
from backend.domain.events import AGENT_DECISION_TOPIC
from backend.domain.exceptions import LlmError, ResourceNotFoundError
from backend.domain.value_objects import Channel, TenantId

_REASONING_MAX = 4000
_SENDABLE = (Channel.EMAIL, Channel.SMS)


def _parse_decision(text: str) -> tuple[Channel, str]:
    """Parse the LLM's JSON reply. Raises ValueError on anything unusable."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`").strip()
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()
    payload: Any = json.loads(cleaned)
    if not isinstance(payload, dict):
        raise ValueError("llm reply is not a JSON object")
    channel = Channel(str(payload.get("channel", "")).strip().lower())
    reasoning = str(payload.get("reasoning", "")).strip()
    return channel, reasoning


def _fallback_channel(available: list[Channel]) -> Channel:
    if Channel.EMAIL in available:
        return Channel.EMAIL
    if Channel.SMS in available:
        return Channel.SMS
    return Channel.EMAIL


class DecideNotificationChannel:
    def __init__(
        self,
        contract_repo: ContractRepositoryPort,
        consent_repo: ConsentRepositoryPort,
        response_repo: ResponseRepositoryPort,
        decision_repo: DecisionRepositoryPort,
        audit_repo: AuditRepositoryPort,
        event_bus: EventBusPort,
        llm: LlmPort,
        metrics: MetricsPort,
        *,
        prompt_ab_split: float = 0.0,
        llm_model: str = "",
        llm_base_url: str = "",
        mlflow: MlflowPort | None = None,
    ) -> None:
        self._contract_repo = contract_repo
        self._consent_repo = consent_repo
        self._response_repo = response_repo
        self._decision_repo = decision_repo
        self._audit_repo = audit_repo
        self._event_bus = event_bus
        self._llm = llm
        self._metrics = metrics
        self._prompt_ab_split = prompt_ab_split
        self._llm_model = llm_model
        self._llm_base_url = llm_base_url
        self._mlflow = mlflow

    async def execute(
        self,
        *,
        tenant_id: UUID,
        contract_id: UUID,
        template: str,
        actor: str,
        request_id: str,
        today: date,
    ) -> AgentDecision:
        contract = self._contract_repo.get_by_id(TenantId(tenant_id), contract_id)
        if contract is None:
            raise ResourceNotFoundError("contract not found")

        consented = [
            consent.channel
            for consent in self._consent_repo.list_by_contract(contract.id)
            if consent.revoked_at is None
        ]
        available = [channel for channel in _SENDABLE if channel in consented]
        days_to_expiry = (contract.end_date - today).days if contract.end_date else None
        prior_responses = len(self._response_repo.list_by_contract(contract.id))

        variant = select_prompt_variant(
            contract_id=contract.id, template=template, ab_split=self._prompt_ab_split
        )

        chosen: Channel
        reasoning: str
        outcome: str
        model = self._llm_model
        base_url = self._llm_base_url
        temperature = 0.0
        tool_calls: list[dict[str, Any]] = []

        if not available:
            chosen = _fallback_channel(available)
            outcome = "fallback"
            reasoning = "fallback: no active consented channel"
        else:
            user_message = build_user_message(
                template=template,
                consented_channels=[channel.value for channel in available],
                days_to_expiry=days_to_expiry,
                prior_responses=prior_responses,
            )
            tool_calls.append(
                {
                    "tool": "llm_chat",
                    "prompt_version": variant.version,
                    "template": template,
                }
            )
            try:
                completion = self._llm.complete(system=variant.system, user=user_message)
                model = completion.model
                base_url = completion.base_url
                temperature = completion.temperature
                picked, picked_reasoning = _parse_decision(completion.text)
                if picked not in available:
                    raise ValueError(f"llm picked unconsented channel {picked.value!r}")
                chosen = picked
                reasoning = picked_reasoning or "llm decision"
                outcome = "llm"
            except (LlmError, ValueError) as exc:
                chosen = _fallback_channel(available)
                outcome = "fallback"
                reasoning = f"fallback: {exc}"

        now = datetime.now(UTC)
        decision = AgentDecision(
            id=uuid4(),
            contract_id=contract.id,
            chosen_channel=chosen,
            reasoning=reasoning[:_REASONING_MAX],
            tool_calls=tool_calls,
            outcome=outcome,
            prompt_version=variant.version,
            llm_model=model,
            temperature=temperature,
            llm_base_url=base_url,
            mlflow_run_id="",
            created_at=now,
        )
        if self._mlflow is not None:
            try:
                run_id = self._mlflow.log_decision(decision)
            except Exception:  # tracking is observability only — never block
                run_id = ""
            if run_id:
                decision = replace(decision, mlflow_run_id=run_id)
        self._decision_repo.create(decision)
        self._metrics.record_agent_decision(outcome)
        self._audit_repo.create(
            AuditLog(
                id=uuid4(),
                tenant_id=TenantId(tenant_id),
                actor=actor,
                action="agent.decision",
                entity="agent_decision",
                entity_id=decision.id,
                before=None,
                after={
                    "channel": chosen.value,
                    "outcome": outcome,
                    "prompt_version": variant.version,
                },
                request_id=request_id,
                timestamp=now,
            )
        )
        self._event_bus.publish(
            AGENT_DECISION_TOPIC,
            key=str(contract.id),
            payload={
                "event": AGENT_DECISION_TOPIC,
                "decision_id": str(decision.id),
                "contract_id": str(contract.id),
                "tenant_id": str(tenant_id),
                "channel": chosen.value,
                "outcome": outcome,
                "prompt_version": variant.version,
            },
        )
        return decision
