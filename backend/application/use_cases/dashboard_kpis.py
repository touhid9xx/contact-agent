"""Tenant dashboard KPIs: counts assembled from repository aggregates."""

from dataclasses import dataclass
from uuid import UUID

from backend.application.ports import (
    ContractRepositoryPort,
    DecisionRepositoryPort,
    EscalationRepositoryPort,
    FieldRepositoryPort,
    NotificationRepositoryPort,
    VoiceRepositoryPort,
)
from backend.domain.value_objects import (
    Channel,
    ContractStatus,
    EscalationStatus,
    NotificationStatus,
    TenantId,
)

_DECISIONS_LIMIT = 1000


@dataclass(frozen=True, slots=True)
class DashboardKpis:
    contracts_by_status: dict[str, int]
    notifications_by_status: dict[str, int]
    notifications_by_channel: dict[str, int]
    escalations_by_status: dict[str, int]
    agent_decisions_total: int
    agent_decisions_llm: int
    agent_decisions_fallback: int
    voice_calls_by_amd: dict[str, int]
    fields_needs_review: int


class GetDashboardKpis:
    def __init__(
        self,
        contract_repo: ContractRepositoryPort,
        notification_repo: NotificationRepositoryPort,
        escalation_repo: EscalationRepositoryPort,
        decision_repo: DecisionRepositoryPort,
        voice_repo: VoiceRepositoryPort,
        field_repo: FieldRepositoryPort,
    ) -> None:
        self._contract_repo = contract_repo
        self._notification_repo = notification_repo
        self._escalation_repo = escalation_repo
        self._decision_repo = decision_repo
        self._voice_repo = voice_repo
        self._field_repo = field_repo

    async def execute(self, *, tenant_id: UUID) -> DashboardKpis:
        tenant = TenantId(tenant_id)
        decisions = self._decision_repo.list_recent(tenant, limit=_DECISIONS_LIMIT)
        voice_calls = self._voice_repo.list_by_tenant(tenant, limit=_DECISIONS_LIMIT)

        voice_by_amd: dict[str, int] = {}
        for call in voice_calls:
            voice_by_amd[call.amd_result.value] = voice_by_amd.get(call.amd_result.value, 0) + 1

        return DashboardKpis(
            contracts_by_status={
                status.value: self._contract_repo.count_by_tenant(
                    tenant, status=status, include_deleted=True
                )
                for status in ContractStatus
            },
            notifications_by_status={
                status.value: self._notification_repo.count_by_tenant(tenant, status=status)
                for status in NotificationStatus
            },
            notifications_by_channel={
                channel.value: self._notification_repo.count_by_channel(tenant, channel)
                for channel in Channel
            },
            escalations_by_status={
                status.value: self._escalation_repo.count_by_tenant(tenant, status=status)
                for status in EscalationStatus
            },
            agent_decisions_total=len(decisions),
            agent_decisions_llm=sum(1 for d in decisions if d.outcome == "llm"),
            agent_decisions_fallback=sum(1 for d in decisions if d.outcome == "fallback"),
            voice_calls_by_amd=voice_by_amd,
            fields_needs_review=self._field_repo.count_needs_review_by_tenant(tenant),
        )
