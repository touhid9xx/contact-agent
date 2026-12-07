"""Track an inbound customer response (webhook-driven).

Any recorded response stops the escalation clock (contract -> RESPONDED when
notified/scheduled). A STOP text revokes the SMS consent immediately.
Unmatched inbound (unknown contract, missing contract_id) records nothing
and reports None — the webhook still answers 200 so the sender does not
retry-loop. Tenant is derived from the contract row (the webhook layer has
already verified HMAC signature, timestamp freshness, and idempotency).
"""

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from backend.application.ports import (
    AuditRepositoryPort,
    ConsentRepositoryPort,
    ContractRepositoryPort,
    EventBusPort,
    ResponseRepositoryPort,
)
from backend.domain.entities import AuditLog, CustomerResponse
from backend.domain.events import CUSTOMER_RESPONDED_TOPIC
from backend.domain.value_objects import Channel, ContractStatus


class TrackResponse:
    def __init__(
        self,
        contract_repo: ContractRepositoryPort,
        response_repo: ResponseRepositoryPort,
        consent_repo: ConsentRepositoryPort,
        audit_repo: AuditRepositoryPort,
        event_bus: EventBusPort,
    ) -> None:
        self._contract_repo = contract_repo
        self._response_repo = response_repo
        self._consent_repo = consent_repo
        self._audit_repo = audit_repo
        self._event_bus = event_bus

    async def execute(
        self,
        *,
        contract_id: UUID | None,
        channel: Channel,
        text: str,
        payload: dict[str, Any],
        request_id: str,
    ) -> CustomerResponse | None:
        """Store the response and apply STOP/RESPONDED side effects.

        Returns the stored CustomerResponse, or None when unmatched.
        """
        if contract_id is None:
            return None
        contract = self._contract_repo.get_by_id_any_tenant(contract_id)
        if contract is None:
            return None

        now = datetime.now(UTC)
        response = CustomerResponse(
            id=uuid4(),
            contract_id=contract.id,
            channel=channel,
            payload=payload,
            received_at=now,
        )
        self._response_repo.create(response)

        is_stop = text.strip().upper().startswith("STOP")
        if is_stop:
            for consent in self._consent_repo.list_by_contract(contract.id):
                if consent.channel is Channel.SMS and consent.revoked_at is None:
                    self._consent_repo.update(replace(consent, revoked_at=now))

        if contract.status in (ContractStatus.NOTIFIED, ContractStatus.SCHEDULED):
            self._contract_repo.update(
                replace(contract, status=ContractStatus.RESPONDED, updated_at=now)
            )

        self._audit_repo.create(
            AuditLog(
                id=uuid4(),
                tenant_id=contract.tenant_id,
                actor="webhook:textbee",
                action="customer.responded" if not is_stop else "customer.opted_out",
                entity="customer_response",
                entity_id=response.id,
                before=None,
                after={"channel": channel.value, "text": text[:120]},
                request_id=request_id,
                timestamp=now,
            )
        )
        self._event_bus.publish(
            CUSTOMER_RESPONDED_TOPIC,
            key=str(contract.id),
            payload={
                "event": CUSTOMER_RESPONDED_TOPIC,
                "contract_id": str(contract.id),
                "tenant_id": str(contract.tenant_id.value),
                "channel": channel.value,
                "is_stop": is_stop,
            },
        )
        return response
