"""Dispatch one notification through its channel adapter.

FAIL-SAFE RULES: never send without active consent for the channel; never
send without a recipient value from extraction; unknown channels (voice
before B10) fail gracefully as FAILED, never an unhandled 500. Terminal
state + Kafka event (notification.sent / notification.failed) always update
together with the row version (optimistic CAS).
"""

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID

from backend.application.ports import (
    ChannelRegistryPort,
    ConsentRepositoryPort,
    ContractRepositoryPort,
    EventBusPort,
    FieldRepositoryPort,
    MetricsPort,
    NotificationRepositoryPort,
    TemplateRendererPort,
)
from backend.domain.entities import Notification
from backend.domain.events import NOTIFICATION_FAILED_TOPIC, NOTIFICATION_SENT_TOPIC
from backend.domain.exceptions import ResourceNotFoundError
from backend.domain.value_objects import Channel, FieldName, NotificationStatus, TenantId


class DispatchNotification:
    def __init__(
        self,
        notification_repo: NotificationRepositoryPort,
        contract_repo: ContractRepositoryPort,
        field_repo: FieldRepositoryPort,
        consent_repo: ConsentRepositoryPort,
        channel_registry: ChannelRegistryPort,
        template_renderer: TemplateRendererPort,
        event_bus: EventBusPort,
        metrics: MetricsPort,
    ) -> None:
        self._notification_repo = notification_repo
        self._contract_repo = contract_repo
        self._field_repo = field_repo
        self._consent_repo = consent_repo
        self._channel_registry = channel_registry
        self._template_renderer = template_renderer
        self._event_bus = event_bus
        self._metrics = metrics

    async def execute(self, *, tenant_id: UUID, notification_id: UUID) -> Notification:
        notification = self._notification_repo.get_by_id(notification_id)
        if notification is None:
            raise ResourceNotFoundError("notification not found")
        contract = self._contract_repo.get_by_id(TenantId(tenant_id), notification.contract_id)
        if contract is None:
            raise ResourceNotFoundError("notification not found")
        if notification.status is NotificationStatus.SENT:
            return notification

        channel = notification.channel
        if self._consent_repo.get_active(contract.id, channel) is None:
            return self._finish(
                notification,
                status=NotificationStatus.SKIPPED,
                reason="consent_missing",
            )

        recipient = self._recipient(contract.id, channel)
        if not recipient:
            return self._finish(
                notification,
                status=NotificationStatus.SKIPPED,
                reason="recipient_missing",
            )

        try:
            sender = self._channel_registry.get(channel)
        except (KeyError, ValueError):
            return self._finish(
                notification,
                status=NotificationStatus.FAILED,
                reason="channel_unavailable",
            )

        subject, body = self._template_renderer.render(
            notification.template,
            channel,
            {
                "template": notification.template,
                "contract_id": str(contract.id),
                "end_date": contract.end_date.isoformat() if contract.end_date else "",
            },
        )
        result = sender.send(recipient=recipient, subject=subject, body=body)
        if result.ok:
            updated = self._notification_repo.update(
                replace(
                    notification,
                    status=NotificationStatus.SENT,
                    sent_at=datetime.now(UTC),
                )
            )
            self._metrics.record_notification(channel.value, "sent")
            self._event_bus.publish(
                NOTIFICATION_SENT_TOPIC,
                key=str(contract.id),
                payload={
                    "event": NOTIFICATION_SENT_TOPIC,
                    "notification_id": str(notification.id),
                    "contract_id": str(contract.id),
                    "tenant_id": str(tenant_id),
                    "channel": channel.value,
                },
            )
            return updated
        return self._finish(
            notification,
            status=NotificationStatus.FAILED,
            reason=result.error or "send_failed",
        )

    def _recipient(self, contract_id: UUID, channel: Channel) -> str | None:
        wanted = FieldName.EMAIL if channel is Channel.EMAIL else FieldName.PHONE
        for field in self._field_repo.list_by_contract(contract_id):
            if field.field_name is wanted and field.value:
                return field.value
        return None

    def _finish(
        self,
        notification: Notification,
        *,
        status: NotificationStatus,
        reason: str,
    ) -> Notification:
        updated = self._notification_repo.update(replace(notification, status=status))
        self._metrics.record_notification(notification.channel.value, status.value)
        self._event_bus.publish(
            NOTIFICATION_FAILED_TOPIC,
            key=str(notification.contract_id),
            payload={
                "event": NOTIFICATION_FAILED_TOPIC,
                "notification_id": str(notification.id),
                "contract_id": str(notification.contract_id),
                "channel": notification.channel.value,
                "outcome": "skipped" if status is NotificationStatus.SKIPPED else "failed",
                "reason": reason,
            },
        )
        return updated
