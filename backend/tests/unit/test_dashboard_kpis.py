"""GetDashboardKpis assembly from fake aggregate repositories."""

from uuid import uuid4

import pytest
from backend.application.use_cases.dashboard_kpis import GetDashboardKpis
from backend.domain.entities import AgentDecision, VoiceCall
from backend.domain.value_objects import (
    AmdResult,
    Channel,
    ContractStatus,
    EscalationStatus,
    NotificationStatus,
    TenantId,
)

TENANT = TenantId(uuid4())


class FakeContracts:
    def count_by_tenant(
        self,
        tenant_id: TenantId,
        *,
        status: ContractStatus | None = None,
        include_deleted: bool = False,
    ) -> int:
        counts: dict[ContractStatus | None, int] = {
            ContractStatus.SCHEDULED: 3,
            ContractStatus.DELETED: 1,
        }
        return counts.get(status, 0)


class FakeNotifications:
    def count_by_tenant(
        self, tenant_id: TenantId, *, status: NotificationStatus | None = None
    ) -> int:
        counts: dict[NotificationStatus | None, int] = {
            NotificationStatus.SENT: 5,
            NotificationStatus.FAILED: 2,
        }
        return counts.get(status, 0)

    def count_by_channel(self, tenant_id: TenantId, channel: Channel) -> int:
        return {Channel.EMAIL: 4, Channel.SMS: 3}.get(channel, 0)


class FakeEscalations:
    def count_by_tenant(
        self, tenant_id: TenantId, *, status: EscalationStatus | None = None
    ) -> int:
        counts: dict[EscalationStatus | None, int] = {
            EscalationStatus.OPEN: 1,
            EscalationStatus.RESOLVED: 2,
        }
        return counts.get(status, 0)


def _decision(outcome: str, channel: Channel) -> AgentDecision:
    from datetime import UTC, datetime

    return AgentDecision(
        id=uuid4(),
        contract_id=uuid4(),
        chosen_channel=channel,
        reasoning="r",
        tool_calls=[],
        outcome=outcome,
        prompt_version="channel-v1",
        llm_model="fake",
        temperature=0.0,
        llm_base_url="fake://local",
        mlflow_run_id="",
        created_at=datetime.now(UTC),
    )


class FakeDecisions:
    def list_recent(self, tenant_id: TenantId, limit: int = 50) -> list[AgentDecision]:
        return [
            _decision("llm", Channel.EMAIL),
            _decision("llm", Channel.SMS),
            _decision("fallback", Channel.EMAIL),
        ][:limit]


def _voice_call(amd: AmdResult) -> VoiceCall:
    from datetime import UTC, datetime

    return VoiceCall(
        id=uuid4(),
        contract_id=uuid4(),
        call_id="mock-x",
        amd_result=amd,
        tts_used=amd is AmdResult.HUMAN,
        duration_seconds=42,
        recording_path="",
        dnc_checked=True,
        consent_checked=True,
        created_at=datetime.now(UTC),
    )


class FakeVoice:
    def list_by_tenant(self, tenant_id: TenantId, *, limit: int = 100) -> list[VoiceCall]:
        return [_voice_call(AmdResult.HUMAN), _voice_call(AmdResult.VOICEMAIL)][:limit]


class FakeFields:
    def count_needs_review_by_tenant(self, tenant_id: TenantId) -> int:
        return 7


@pytest.mark.asyncio
async def test_kpis_assembled() -> None:
    kpis = GetDashboardKpis(
        contract_repo=FakeContracts(),  # type: ignore[arg-type]
        notification_repo=FakeNotifications(),  # type: ignore[arg-type]
        escalation_repo=FakeEscalations(),  # type: ignore[arg-type]
        decision_repo=FakeDecisions(),  # type: ignore[arg-type]
        voice_repo=FakeVoice(),  # type: ignore[arg-type]
        field_repo=FakeFields(),  # type: ignore[arg-type]
    )

    result = await kpis.execute(tenant_id=TENANT.value)

    assert result.contracts_by_status["scheduled"] == 3
    assert result.contracts_by_status["deleted"] == 1
    assert result.contracts_by_status["uploaded"] == 0
    assert result.notifications_by_status["sent"] == 5
    assert result.notifications_by_status["failed"] == 2
    assert result.notifications_by_channel == {"email": 4, "sms": 3, "voice": 0}
    assert result.escalations_by_status == {"open": 1, "resolved": 2}
    assert result.agent_decisions_total == 3
    assert result.agent_decisions_llm == 2
    assert result.agent_decisions_fallback == 1
    assert result.voice_calls_by_amd == {"HUMAN": 1, "VOICEMAIL": 1}
    assert result.fields_needs_review == 7
