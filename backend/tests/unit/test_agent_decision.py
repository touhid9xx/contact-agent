"""DecideNotificationChannel with fake ports: LLM pick, validation, fallback."""

import json
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from backend.application.ports import LlmCompletion
from backend.application.use_cases.decide_notification_channel import DecideNotificationChannel
from backend.domain.entities import AgentDecision, Contract, CustomerConsent
from backend.domain.exceptions import LlmError, ResourceNotFoundError
from backend.domain.value_objects import Channel, ContractStatus, TenantId

TENANT = TenantId(uuid4())
NOW = datetime(2026, 12, 7, 12, tzinfo=UTC)
TODAY = date(2026, 12, 7)


def _contract(contract_id: UUID) -> Contract:
    return Contract(
        id=contract_id,
        tenant_id=TENANT,
        uploaded_by=uuid4(),
        status=ContractStatus.SCHEDULED,
        pdf_sha256="a" * 64,
        pdf_path="./x.pdf",
        start_date=None,
        end_date=date(2026, 12, 21),
        version=2,
        created_at=NOW,
        updated_at=NOW,
    )


def _consent(contract_id: UUID, channel: Channel, *, revoked: bool = False) -> CustomerConsent:
    return CustomerConsent(
        id=uuid4(),
        contract_id=contract_id,
        channel=channel,
        granted_at=NOW,
        revoked_at=NOW if revoked else None,
        ip_address="203.0.113.9",
    )


class FakeContracts:
    def __init__(self, contracts: dict[UUID, Contract]) -> None:
        self._contracts = contracts

    def get_by_id(self, tenant_id: TenantId, contract_id: UUID) -> Contract | None:
        contract = self._contracts.get(contract_id)
        return contract if contract is not None and contract.tenant_id == tenant_id else None


class FakeConsents:
    def __init__(self, consents: list[CustomerConsent]) -> None:
        self._consents = consents

    def list_by_contract(self, contract_id: UUID) -> list[CustomerConsent]:
        return [c for c in self._consents if c.contract_id == contract_id]


class FakeResponses:
    def list_by_contract(self, contract_id: UUID) -> list[Any]:
        return []


class FakeDecisions:
    def __init__(self) -> None:
        self.created: list[AgentDecision] = []

    def create(self, decision: AgentDecision) -> AgentDecision:
        self.created.append(decision)
        return decision

    def list_by_contract(self, contract_id: UUID) -> list[AgentDecision]:
        return [d for d in self.created if d.contract_id == contract_id]

    def list_recent(self, tenant_id: TenantId, limit: int = 50) -> list[AgentDecision]:
        return list(self.created)[:limit]


class FakeAudit:
    def __init__(self) -> None:
        self.entries: list[Any] = []

    def create(self, entry: Any) -> Any:
        self.entries.append(entry)
        return entry

    def list_by_tenant(
        self, tenant_id: TenantId, *, limit: int = 100, offset: int = 0
    ) -> list[Any]:
        return list(self.entries)

    def list_by_entity(self, entity: str, entity_id: UUID) -> list[Any]:
        return [e for e in self.entries if e.entity == entity and e.entity_id == entity_id]

    def delete_older_than(self, cutoff: Any, *, dry_run: bool = False) -> int:
        return 0


class FakeBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict[str, Any]]] = []

    def publish(self, topic: str, key: str, payload: dict[str, Any]) -> None:
        self.events.append((topic, key, payload))


class FakeMetrics:
    def __init__(self) -> None:
        self.outcomes: list[str] = []

    def record_extraction(self, confidence: float) -> None: ...

    def record_notification(self, channel: str, status: str) -> None: ...

    def record_escalation(self) -> None: ...

    def record_agent_decision(self, outcome: str) -> None:
        self.outcomes.append(outcome)

    def record_voice_call(self, amd_result: str) -> None: ...


class FakeLlm:
    def __init__(self, *, text: str | None = None, error: Exception | None = None) -> None:
        self._text = text
        self._error = error
        self.calls: list[tuple[str, str]] = []

    def complete(self, *, system: str, user: str) -> LlmCompletion:
        self.calls.append((system, user))
        if self._error is not None:
            raise self._error
        return LlmCompletion(
            text=self._text or "",
            model="test-model",
            base_url="https://llm.example.test/v1",
            temperature=0.0,
        )


class FakeMlflow:
    def __init__(self, run_id: str = "run-xyz", *, error: Exception | None = None) -> None:
        self._run_id = run_id
        self._error = error
        self.logged: list[AgentDecision] = []

    def log_decision(self, decision: AgentDecision) -> str:
        self.logged.append(decision)
        if self._error is not None:
            raise self._error
        return self._run_id


def _stack(
    *,
    contract: Contract,
    consents: list[CustomerConsent],
    llm: FakeLlm,
    ab_split: float = 0.0,
    mlflow: FakeMlflow | None = None,
) -> tuple[DecideNotificationChannel, FakeDecisions, FakeAudit, FakeBus, FakeMetrics]:
    decisions = FakeDecisions()
    audit = FakeAudit()
    bus = FakeBus()
    metrics = FakeMetrics()
    decider = DecideNotificationChannel(
        contract_repo=FakeContracts({contract.id: contract}),  # type: ignore[arg-type]
        consent_repo=FakeConsents(consents),  # type: ignore[arg-type]
        response_repo=FakeResponses(),  # type: ignore[arg-type]
        decision_repo=decisions,
        audit_repo=audit,
        event_bus=bus,
        llm=llm,
        metrics=metrics,
        prompt_ab_split=ab_split,
        llm_model="configured-model",
        llm_base_url="https://configured.example.test/v1",
        mlflow=mlflow,
    )
    return decider, decisions, audit, bus, metrics


def _reply(channel: str, reasoning: str = "because") -> str:
    return json.dumps({"channel": channel, "reasoning": reasoning})


@pytest.mark.asyncio
async def test_llm_pick_persists_decision() -> None:
    contract = _contract(uuid4())
    llm = FakeLlm(text=_reply("sms", "customer prefers text"))
    decider, decisions, audit, bus, metrics = _stack(
        contract=contract,
        consents=[_consent(contract.id, Channel.EMAIL), _consent(contract.id, Channel.SMS)],
        llm=llm,
    )

    decision = await decider.execute(
        tenant_id=TENANT.value,
        contract_id=contract.id,
        template="T-14",
        actor="op@example.com",
        request_id="req-1",
        today=TODAY,
    )

    assert decision.chosen_channel is Channel.SMS
    assert decision.outcome == "llm"
    assert decision.reasoning == "customer prefers text"
    assert decision.prompt_version == "channel-v1"
    assert decision.llm_model == "test-model"
    assert "consented_channels: email,sms" in llm.calls[0][1]
    assert "days_to_expiry: 14" in llm.calls[0][1]
    assert decisions.created == [decision]
    assert len(audit.entries) == 1
    assert bus.events[0][0] == "agent.decision"
    assert metrics.outcomes == ["llm"]


@pytest.mark.asyncio
async def test_unconsented_or_invalid_pick_falls_back() -> None:
    contract = _contract(uuid4())
    llm = FakeLlm(text=_reply("voice", "just call them"))
    decider, decisions, _audit, _bus, metrics = _stack(
        contract=contract,
        consents=[_consent(contract.id, Channel.EMAIL), _consent(contract.id, Channel.SMS)],
        llm=llm,
    )

    decision = await decider.execute(
        tenant_id=TENANT.value,
        contract_id=contract.id,
        template="T-30",
        actor="op@example.com",
        request_id="req-2",
        today=TODAY,
    )

    assert decision.chosen_channel is Channel.EMAIL
    assert decision.outcome == "fallback"
    assert decision.reasoning.startswith("fallback:")
    assert metrics.outcomes == ["fallback"]
    assert decisions.created == [decision]


@pytest.mark.asyncio
async def test_llm_error_and_bad_json_fall_back_to_consented() -> None:
    contract = _contract(uuid4())
    sms_only = [_consent(contract.id, Channel.SMS)]

    decider, _d, _a, _b, _m = _stack(
        contract=contract,
        consents=sms_only,
        llm=FakeLlm(error=LlmError("llm http 503")),
    )
    decision = await decider.execute(
        tenant_id=TENANT.value,
        contract_id=contract.id,
        template="T-14",
        actor="op@example.com",
        request_id="req-3",
        today=TODAY,
    )
    assert decision.chosen_channel is Channel.SMS
    assert decision.outcome == "fallback"
    assert decision.llm_model == "configured-model"

    decider2, _d2, _a2, _b2, _m2 = _stack(
        contract=contract,
        consents=sms_only,
        llm=FakeLlm(text="not json at all"),
    )
    decision2 = await decider2.execute(
        tenant_id=TENANT.value,
        contract_id=contract.id,
        template="T-14",
        actor="op@example.com",
        request_id="req-4",
        today=TODAY,
    )
    assert decision2.chosen_channel is Channel.SMS
    assert decision2.outcome == "fallback"


@pytest.mark.asyncio
async def test_no_consents_skips_llm_and_falls_back() -> None:
    contract = _contract(uuid4())
    llm = FakeLlm(text=_reply("sms"))
    decider, _d, _a, _b, _m = _stack(
        contract=contract,
        consents=[_consent(contract.id, Channel.SMS, revoked=True)],
        llm=llm,
    )

    decision = await decider.execute(
        tenant_id=TENANT.value,
        contract_id=contract.id,
        template="T-14",
        actor="op@example.com",
        request_id="req-5",
        today=TODAY,
    )

    assert llm.calls == []
    assert decision.chosen_channel is Channel.EMAIL
    assert decision.outcome == "fallback"
    assert decision.tool_calls == []


@pytest.mark.asyncio
async def test_ab_split_selects_prompt_version() -> None:
    contract = _contract(uuid4())
    consents = [_consent(contract.id, Channel.EMAIL)]

    decider_v2, _d, _a, _b, _m = _stack(
        contract=contract, consents=consents, llm=FakeLlm(text=_reply("email")), ab_split=1.0
    )
    decision_v2 = await decider_v2.execute(
        tenant_id=TENANT.value,
        contract_id=contract.id,
        template="T-60",
        actor="op@example.com",
        request_id="req-6",
        today=TODAY,
    )
    assert decision_v2.prompt_version == "channel-v2"

    decider_v1, _d1, _a1, _b1, _m1 = _stack(
        contract=contract, consents=consents, llm=FakeLlm(text=_reply("email")), ab_split=0.0
    )
    decision_v1 = await decider_v1.execute(
        tenant_id=TENANT.value,
        contract_id=contract.id,
        template="T-60",
        actor="op@example.com",
        request_id="req-7",
        today=TODAY,
    )
    assert decision_v1.prompt_version == "channel-v1"


@pytest.mark.asyncio
async def test_code_fenced_reply_parses() -> None:
    contract = _contract(uuid4())
    fenced = f"```json\n{_reply('sms', 'fenced')}\n```"
    decider, _d, _a, _b, _m = _stack(
        contract=contract,
        consents=[_consent(contract.id, Channel.SMS)],
        llm=FakeLlm(text=fenced),
    )

    decision = await decider.execute(
        tenant_id=TENANT.value,
        contract_id=contract.id,
        template="T-14",
        actor="op@example.com",
        request_id="req-8",
        today=TODAY,
    )

    assert decision.outcome == "llm"
    assert decision.chosen_channel is Channel.SMS


@pytest.mark.asyncio
async def test_unknown_contract_raises_not_found() -> None:
    contract = _contract(uuid4())
    decider, _d, _a, _b, _m = _stack(contract=contract, consents=[], llm=FakeLlm())

    with pytest.raises(ResourceNotFoundError):
        await decider.execute(
            tenant_id=TENANT.value,
            contract_id=uuid4(),
            template="T-14",
            actor="op@example.com",
            request_id="req-9",
            today=TODAY,
        )


@pytest.mark.asyncio
async def test_mlflow_run_id_recorded_and_failure_is_soft() -> None:
    contract = _contract(uuid4())
    consents = [_consent(contract.id, Channel.EMAIL)]

    mlflow = FakeMlflow("run-abc")
    decider, decisions, _a, _b, _m = _stack(
        contract=contract, consents=consents, llm=FakeLlm(text=_reply("email")), mlflow=mlflow
    )
    decision = await decider.execute(
        tenant_id=TENANT.value,
        contract_id=contract.id,
        template="T-14",
        actor="op@example.com",
        request_id="req-10",
        today=TODAY,
    )
    assert decision.mlflow_run_id == "run-abc"
    assert decisions.created[0].mlflow_run_id == "run-abc"
    assert len(mlflow.logged) == 1

    decider2, _d2, _a2, _b2, _m2 = _stack(
        contract=contract,
        consents=consents,
        llm=FakeLlm(text=_reply("email")),
        mlflow=FakeMlflow(error=RuntimeError("mlflow down")),
    )
    decision2 = await decider2.execute(
        tenant_id=TENANT.value,
        contract_id=contract.id,
        template="T-14",
        actor="op@example.com",
        request_id="req-11",
        today=TODAY,
    )
    assert decision2.mlflow_run_id == ""
