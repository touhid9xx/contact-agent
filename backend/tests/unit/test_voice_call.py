"""PlaceVoiceCall with fake ports: TCPA guards, AMD gating, persistence."""

from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from backend.application.ports import VoiceCallPlacement
from backend.application.use_cases.place_voice_call import PlaceVoiceCall
from backend.domain.entities import Contract, CustomerConsent, ExtractedField, VoiceCall
from backend.domain.exceptions import (
    ComplianceError,
    NotificationError,
    ResourceNotFoundError,
    ValidationError,
)
from backend.domain.value_objects import (
    AmdResult,
    Channel,
    ContractStatus,
    ExtractionMethod,
    FieldName,
    TenantId,
)

TENANT = TenantId(uuid4())
NOW = datetime(2026, 12, 7, 12, tzinfo=UTC)
PHONE = "+44 20 7946 0958"


def _contract(contract_id: UUID) -> Contract:
    return Contract(
        id=contract_id,
        tenant_id=TENANT,
        uploaded_by=uuid4(),
        status=ContractStatus.NOTIFIED,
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


def _phone_field(contract_id: UUID, value: str = PHONE) -> ExtractedField:
    return ExtractedField(
        id=uuid4(),
        contract_id=contract_id,
        field_name=FieldName.PHONE,
        value=value,
        confidence=0.95,
        method=ExtractionMethod.REGEX,
        source_span="phone",
        needs_review=False,
        version=1,
        created_at=NOW,
    )


class FakeContracts:
    def __init__(self, contracts: dict[UUID, Contract]) -> None:
        self._contracts = contracts

    def get_by_id(self, tenant_id: TenantId, contract_id: UUID) -> Contract | None:
        contract = self._contracts.get(contract_id)
        return contract if contract is not None and contract.tenant_id == tenant_id else None


class FakeFields:
    def __init__(self, fields: list[ExtractedField]) -> None:
        self._fields = fields

    def list_by_contract(self, contract_id: UUID) -> list[ExtractedField]:
        return [f for f in self._fields if f.contract_id == contract_id]


class FakeConsents:
    def __init__(self, consents: list[CustomerConsent]) -> None:
        self._consents = consents

    def get_active(self, contract_id: UUID, channel: Channel) -> CustomerConsent | None:
        return next(
            (
                c
                for c in self._consents
                if c.contract_id == contract_id and c.channel is channel and c.revoked_at is None
            ),
            None,
        )


class FakeVoiceRepo:
    def __init__(self) -> None:
        self.created: list[VoiceCall] = []

    def create(self, call: VoiceCall) -> VoiceCall:
        self.created.append(call)
        return call

    def get_by_call_id(self, call_id: str) -> VoiceCall | None:
        return next((c for c in self.created if c.call_id == call_id), None)

    def list_by_contract(self, contract_id: UUID) -> list[VoiceCall]:
        return [c for c in self.created if c.contract_id == contract_id]

    def list_by_tenant(self, tenant_id: TenantId, *, limit: int = 100) -> list[VoiceCall]:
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

    def delete_older_than(self, cutoff: datetime, *, dry_run: bool = False) -> int:
        return 0


class FakeBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict[str, Any]]] = []

    def publish(self, topic: str, key: str, payload: dict[str, Any]) -> None:
        self.events.append((topic, key, payload))


class FakeMetrics:
    def __init__(self) -> None:
        self.voice_calls: list[str] = []

    def record_extraction(self, confidence: float) -> None: ...

    def record_notification(self, channel: str, status: str) -> None: ...

    def record_escalation(self) -> None: ...

    def record_agent_decision(self, outcome: str) -> None: ...

    def record_voice_call(self, amd_result: str) -> None:
        self.voice_calls.append(amd_result)


class FakeRenderer:
    def render(self, template: str, channel: Channel, context: dict[str, str]) -> tuple[str, str]:
        assert channel is Channel.VOICE
        return ("", f"voice body for {context['contract_id']}")


class FakeAmd:
    def __init__(self, result: AmdResult = AmdResult.HUMAN) -> None:
        self._result = result
        self.calls = 0

    def classify(self, *, recipient: str, audio_ref: str) -> AmdResult:
        self.calls += 1
        return self._result


class FakeTts:
    def __init__(self) -> None:
        self.texts: list[str] = []

    def synthesize(self, *, text: str, channel: Channel) -> str:
        self.texts.append(text)
        return "stub-tts://voice/fake.wav"


class FakeVoicePort:
    def __init__(self, *, error: Exception | None = None) -> None:
        self._error = error
        self.placed: list[tuple[str, str]] = []

    def place(self, *, recipient: str, audio_ref: str) -> VoiceCallPlacement:
        self.placed.append((recipient, audio_ref))
        if self._error is not None:
            raise self._error
        return VoiceCallPlacement(call_id="call-123", duration_seconds=42)


class FakeDnc:
    def __init__(self, blocked: bool = False) -> None:
        self._blocked = blocked

    def is_blocked(self, recipient: str) -> bool:
        return self._blocked

    def list_blocked(self) -> list[str]:
        return []

    def add(self, recipient: str) -> None:
        self._blocked = True


def _stack(
    *,
    contract: Contract,
    consents: list[CustomerConsent],
    fields: list[ExtractedField],
    amd_result: AmdResult = AmdResult.HUMAN,
    dnc_blocked: bool = False,
    voice_error: Exception | None = None,
) -> tuple[PlaceVoiceCall, FakeVoiceRepo, FakeAmd, FakeTts, FakeVoicePort, FakeMetrics, FakeBus]:
    voice_repo = FakeVoiceRepo()
    amd = FakeAmd(amd_result)
    tts = FakeTts()
    voice_port = FakeVoicePort(error=voice_error)
    metrics = FakeMetrics()
    bus = FakeBus()
    caller = PlaceVoiceCall(
        contract_repo=FakeContracts({contract.id: contract}),  # type: ignore[arg-type]
        field_repo=FakeFields(fields),  # type: ignore[arg-type]
        consent_repo=FakeConsents(consents),  # type: ignore[arg-type]
        voice_repo=voice_repo,
        audit_repo=FakeAudit(),
        event_bus=bus,
        template_renderer=FakeRenderer(),
        amd=amd,
        tts=tts,
        voice_port=voice_port,
        dnc=FakeDnc(dnc_blocked),
        metrics=metrics,
        window_start_hour=8,
        window_end_hour=21,
    )
    return caller, voice_repo, amd, tts, voice_port, metrics, bus


def _voice_consent(contract_id: UUID) -> list[CustomerConsent]:
    return [_consent(contract_id, Channel.VOICE)]


@pytest.mark.asyncio
async def test_human_answer_speaks_tts_and_persists() -> None:
    contract = _contract(uuid4())
    caller, repo, amd, tts, voice_port, metrics, bus = _stack(
        contract=contract,
        consents=_voice_consent(contract.id),
        fields=[_phone_field(contract.id)],
    )

    call = await caller.execute(
        tenant_id=TENANT.value,
        contract_id=contract.id,
        template="T-14",
        actor="op@example.com",
        request_id="req-1",
        now=NOW,
    )

    assert call.amd_result is AmdResult.HUMAN
    assert call.tts_used is True
    assert call.duration_seconds == 42
    assert call.call_id == "call-123"
    assert call.dnc_checked is True and call.consent_checked is True
    assert tts.texts and "voice body for" in tts.texts[0]
    assert voice_port.placed == [(PHONE, "stub-tts://voice/fake.wav")]
    assert repo.created == [call]
    assert metrics.voice_calls == ["HUMAN"]
    assert bus.events[0][0] == "voice.call_completed"


@pytest.mark.asyncio
async def test_voicemail_skips_tts_and_caps_duration() -> None:
    contract = _contract(uuid4())
    caller, repo, _amd, tts, voice_port, _m, _b = _stack(
        contract=contract,
        consents=_voice_consent(contract.id),
        fields=[_phone_field(contract.id)],
        amd_result=AmdResult.VOICEMAIL,
    )

    call = await caller.execute(
        tenant_id=TENANT.value,
        contract_id=contract.id,
        template="T-14",
        actor="op@example.com",
        request_id="req-2",
        now=NOW,
    )

    assert call.amd_result is AmdResult.VOICEMAIL
    assert call.tts_used is False
    assert call.duration_seconds == 5
    assert tts.texts == []
    assert voice_port.placed == [(PHONE, "")]
    assert repo.created == [call]


@pytest.mark.asyncio
async def test_missing_or_revoked_consent_blocks_before_call() -> None:
    contract = _contract(uuid4())
    for consents in ([], [_consent(contract.id, Channel.VOICE, revoked=True)]):
        caller, repo, amd, _t, voice_port, _m, _b = _stack(
            contract=contract, consents=consents, fields=[_phone_field(contract.id)]
        )
        with pytest.raises(ComplianceError):
            await caller.execute(
                tenant_id=TENANT.value,
                contract_id=contract.id,
                template="T-14",
                actor="op@example.com",
                request_id="req-3",
                now=NOW,
            )
        assert amd.calls == 0
        assert voice_port.placed == []
        assert repo.created == []


@pytest.mark.asyncio
async def test_dnc_and_calling_window_block() -> None:
    contract = _contract(uuid4())
    caller, _r, _a, _t, voice_port, _m, _b = _stack(
        contract=contract,
        consents=_voice_consent(contract.id),
        fields=[_phone_field(contract.id)],
        dnc_blocked=True,
    )
    with pytest.raises(ComplianceError):
        await caller.execute(
            tenant_id=TENANT.value,
            contract_id=contract.id,
            template="T-14",
            actor="op@example.com",
            request_id="req-4",
            now=NOW,
        )
    assert voice_port.placed == []

    caller2, _r2, _a2, _t2, voice_port2, _m2, _b2 = _stack(
        contract=contract,
        consents=_voice_consent(contract.id),
        fields=[_phone_field(contract.id)],
    )
    night = datetime(2026, 12, 7, 23, tzinfo=UTC)
    with pytest.raises(ComplianceError):
        await caller2.execute(
            tenant_id=TENANT.value,
            contract_id=contract.id,
            template="T-14",
            actor="op@example.com",
            request_id="req-5",
            now=night,
        )
    assert voice_port2.placed == []


@pytest.mark.asyncio
async def test_missing_phone_and_unknown_contract() -> None:
    contract = _contract(uuid4())
    caller, _r, _a, _t, _v, _m, _b = _stack(
        contract=contract, consents=_voice_consent(contract.id), fields=[]
    )
    with pytest.raises(ValidationError):
        await caller.execute(
            tenant_id=TENANT.value,
            contract_id=contract.id,
            template="T-14",
            actor="op@example.com",
            request_id="req-6",
            now=NOW,
        )

    with pytest.raises(ResourceNotFoundError):
        await caller.execute(
            tenant_id=TENANT.value,
            contract_id=uuid4(),
            template="T-14",
            actor="op@example.com",
            request_id="req-7",
            now=NOW,
        )


@pytest.mark.asyncio
async def test_telephony_failure_propagates_without_row() -> None:
    contract = _contract(uuid4())
    caller, repo, _a, _t, _v, _m, _b = _stack(
        contract=contract,
        consents=_voice_consent(contract.id),
        fields=[_phone_field(contract.id)],
        voice_error=NotificationError("pyvoip unavailable"),
    )

    with pytest.raises(NotificationError):
        await caller.execute(
            tenant_id=TENANT.value,
            contract_id=contract.id,
            template="T-14",
            actor="op@example.com",
            request_id="req-8",
            now=NOW,
        )
    assert repo.created == []
