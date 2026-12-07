"""Escalation scan: notified > window days ago with no response -> escalate.

Idempotent: an OPEN escalation for the contract blocks duplicates. Each
trigger audits, emits escalation.triggered, and records the metric.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from uuid import uuid4

from backend.application.ports import (
    AuditRepositoryPort,
    ContractRepositoryPort,
    EscalationRepositoryPort,
    EventBusPort,
    MetricsPort,
    NotificationRepositoryPort,
    ResponseRepositoryPort,
)
from backend.domain.entities import AuditLog, Escalation
from backend.domain.events import ESCALATION_TRIGGERED_TOPIC
from backend.domain.value_objects import ContractStatus, EscalationStatus, NotificationStatus

_SCAN_PAGE_SIZE = 500


@dataclass(frozen=True, slots=True)
class EscalationSummary:
    scanned: int
    created: int
    already_open: int


class TriggerEscalations:
    def __init__(
        self,
        contract_repo: ContractRepositoryPort,
        notification_repo: NotificationRepositoryPort,
        response_repo: ResponseRepositoryPort,
        escalation_repo: EscalationRepositoryPort,
        audit_repo: AuditRepositoryPort,
        event_bus: EventBusPort,
        metrics: MetricsPort,
        *,
        response_window_days: int = 14,
    ) -> None:
        self._contract_repo = contract_repo
        self._notification_repo = notification_repo
        self._response_repo = response_repo
        self._escalation_repo = escalation_repo
        self._audit_repo = audit_repo
        self._event_bus = event_bus
        self._metrics = metrics
        self._response_window_days = response_window_days

    async def execute(self, *, today: date) -> EscalationSummary:
        scanned = 0
        created = 0
        already_open = 0
        cutoff = datetime.combine(
            today - timedelta(days=self._response_window_days), time.min, tzinfo=UTC
        )

        offset = 0
        while True:
            notifications = self._notification_repo.list_by_status(
                NotificationStatus.SENT, limit=_SCAN_PAGE_SIZE, offset=offset
            )
            if not notifications:
                break
            for notification in notifications:
                scanned += 1
                if notification.sent_at is None or notification.sent_at >= cutoff:
                    continue
                if self._escalation_repo.get_open(notification.contract_id) is not None:
                    already_open += 1
                    continue
                responses = self._response_repo.list_by_contract(notification.contract_id)
                if any(r.received_at > notification.sent_at for r in responses):
                    continue
                contract = self._contract_repo.get_by_id_any_tenant(notification.contract_id)
                if contract is None or contract.status is ContractStatus.RESPONDED:
                    continue
                escalation = Escalation(
                    id=uuid4(),
                    contract_id=notification.contract_id,
                    triggered_at=datetime.now(UTC),
                    resolved_at=None,
                    resolved_by=None,
                    status=EscalationStatus.OPEN,
                    reason=(
                        f"no customer response within {self._response_window_days} days "
                        f"of {notification.template} notification via {notification.channel.value}"
                    ),
                )
                self._escalation_repo.create(escalation)
                created += 1
                self._metrics.record_escalation()
                self._audit_repo.create(
                    AuditLog(
                        id=uuid4(),
                        tenant_id=contract.tenant_id,
                        actor="system:escalation-scan",
                        action="escalation.triggered",
                        entity="escalation",
                        entity_id=escalation.id,
                        before=None,
                        after={"contract_id": str(notification.contract_id)},
                        request_id="escalation-scan",
                        timestamp=datetime.now(UTC),
                    )
                )
                self._event_bus.publish(
                    ESCALATION_TRIGGERED_TOPIC,
                    key=str(notification.contract_id),
                    payload={
                        "event": ESCALATION_TRIGGERED_TOPIC,
                        "contract_id": str(notification.contract_id),
                        "tenant_id": str(contract.tenant_id.value),
                        "escalation_id": str(escalation.id),
                        "notification_id": str(notification.id),
                    },
                )
            if len(notifications) < _SCAN_PAGE_SIZE:
                break
            offset += _SCAN_PAGE_SIZE
        return EscalationSummary(scanned=scanned, created=created, already_open=already_open)
