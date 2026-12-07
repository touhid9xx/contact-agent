"""GDPR data-portability export, contract erasure, and retention purge.

Erasure hard-deletes the contract aggregate (fields/notifications/
responses/consents/decisions/escalations/voice calls) via the contract
repository's transactional delete; the gdpr.erased audit row itself is
retained (it records the lawful erasure act, not customer PII).

Retention runs system-wide: DELETED/EXPIRED contracts past the contract
window, notifications past the notification window, audit rows past the
audit window. dry_run counts without deleting.
"""

import json
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID, uuid4

from backend.application.ports import (
    AuditRepositoryPort,
    ConsentRepositoryPort,
    ContractRepositoryPort,
    DecisionRepositoryPort,
    EscalationRepositoryPort,
    FieldRepositoryPort,
    NotificationRepositoryPort,
    ResponseRepositoryPort,
    VoiceRepositoryPort,
)
from backend.domain.entities import AuditLog
from backend.domain.exceptions import ResourceNotFoundError
from backend.domain.value_objects import ContractStatus, TenantId

_PURGE_BATCH = 500


def _jsonable(value: Any) -> Any:
    return json.loads(json.dumps(value, default=str))


@dataclass(frozen=True, slots=True)
class RetentionReport:
    contracts_purged: int
    notifications_purged: int
    audit_purged: int
    dry_run: bool


class ExportContractData:
    def __init__(
        self,
        contract_repo: ContractRepositoryPort,
        field_repo: FieldRepositoryPort,
        consent_repo: ConsentRepositoryPort,
        notification_repo: NotificationRepositoryPort,
        response_repo: ResponseRepositoryPort,
        decision_repo: DecisionRepositoryPort,
        escalation_repo: EscalationRepositoryPort,
        voice_repo: VoiceRepositoryPort,
    ) -> None:
        self._contract_repo = contract_repo
        self._field_repo = field_repo
        self._consent_repo = consent_repo
        self._notification_repo = notification_repo
        self._response_repo = response_repo
        self._decision_repo = decision_repo
        self._escalation_repo = escalation_repo
        self._voice_repo = voice_repo

    async def execute(self, *, tenant_id: UUID, contract_id: UUID) -> dict[str, Any]:
        contract = self._contract_repo.get_by_id(TenantId(tenant_id), contract_id)
        if contract is None:
            raise ResourceNotFoundError("contract not found")
        bundle: dict[str, Any] = {
            "contract": _jsonable(asdict(contract)),
            "fields": _jsonable(
                [asdict(f) for f in self._field_repo.list_by_contract(contract.id)]
            ),
            "consents": _jsonable(
                [asdict(c) for c in self._consent_repo.list_by_contract(contract.id)]
            ),
            "notifications": _jsonable(
                [asdict(n) for n in self._notification_repo.list_by_contract(contract.id)]
            ),
            "responses": _jsonable(
                [asdict(r) for r in self._response_repo.list_by_contract(contract.id)]
            ),
            "decisions": _jsonable(
                [asdict(d) for d in self._decision_repo.list_by_contract(contract.id)]
            ),
            "escalations": _jsonable(
                [asdict(e) for e in self._escalation_repo.list_by_contract(contract.id)]
            ),
            "voice_calls": _jsonable(
                [asdict(v) for v in self._voice_repo.list_by_contract(contract.id)]
            ),
        }
        return bundle


class EraseContract:
    def __init__(
        self,
        contract_repo: ContractRepositoryPort,
        audit_repo: AuditRepositoryPort,
    ) -> None:
        self._contract_repo = contract_repo
        self._audit_repo = audit_repo

    async def execute(
        self,
        *,
        tenant_id: UUID,
        contract_id: UUID,
        actor: str,
        request_id: str,
    ) -> UUID:
        contract = self._contract_repo.get_by_id(TenantId(tenant_id), contract_id)
        if contract is None:
            raise ResourceNotFoundError("contract not found")
        self._contract_repo.delete(contract.id)
        self._audit_repo.create(
            AuditLog(
                id=uuid4(),
                tenant_id=TenantId(tenant_id),
                actor=actor,
                action="gdpr.erased",
                entity="contract",
                entity_id=contract.id,
                before=None,
                after={"contract_id": str(contract.id)},
                request_id=request_id,
                timestamp=datetime.now(UTC),
            )
        )
        return contract.id


class RunRetention:
    def __init__(
        self,
        contract_repo: ContractRepositoryPort,
        notification_repo: NotificationRepositoryPort,
        audit_repo: AuditRepositoryPort,
    ) -> None:
        self._contract_repo = contract_repo
        self._notification_repo = notification_repo
        self._audit_repo = audit_repo

    async def execute(
        self,
        *,
        today: date,
        contract_days: int,
        notification_days: int,
        audit_days: int,
        dry_run: bool = True,
    ) -> RetentionReport:
        contract_cutoff = today - timedelta(days=contract_days)
        purged = 0
        for status in (ContractStatus.DELETED, ContractStatus.EXPIRED):
            offset = 0
            while True:
                batch = self._contract_repo.list_by_status(
                    status, limit=_PURGE_BATCH, offset=offset
                )
                if not batch:
                    break
                old = [c for c in batch if c.created_at.date() < contract_cutoff]
                if dry_run:
                    purged += len(old)
                    offset += len(batch)
                else:
                    for contract in old:
                        self._contract_repo.delete(contract.id)
                    purged += len(old)
                if len(batch) < _PURGE_BATCH:
                    break

        notifications = self._notification_repo.delete_older_than(
            today - timedelta(days=notification_days), dry_run=dry_run
        )
        audit_cutoff = datetime.combine(today - timedelta(days=audit_days), time.min, tzinfo=UTC)
        audit = self._audit_repo.delete_older_than(audit_cutoff, dry_run=dry_run)
        return RetentionReport(
            contracts_purged=purged,
            notifications_purged=notifications,
            audit_purged=audit,
            dry_run=dry_run,
        )
