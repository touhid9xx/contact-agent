"""SQLAlchemy escalation repository."""

from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column
from sqlalchemy.types import Uuid

from backend.domain.entities import Escalation
from backend.domain.exceptions import ResourceNotFoundError
from backend.domain.value_objects import EscalationStatus, TenantId
from backend.infrastructure.repositories.base import Base, as_utc
from backend.infrastructure.repositories.sqlalchemy_contract import ContractModel


class EscalationModel(Base):
    __tablename__ = "escalation"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    contract_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("contract.id"), nullable=False, index=True
    )
    triggered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=EscalationStatus.OPEN.value
    )
    reason: Mapped[str] = mapped_column(String(512), nullable=False, default="")


def _to_entity(model: EscalationModel) -> Escalation:
    return Escalation(
        id=model.id,
        contract_id=model.contract_id,
        triggered_at=as_utc(model.triggered_at) or model.triggered_at,
        resolved_at=as_utc(model.resolved_at),
        resolved_by=model.resolved_by,
        status=EscalationStatus(model.status),
        reason=model.reason,
    )


class SqlAlchemyEscalationRepository:
    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory

    def create(self, escalation: Escalation) -> Escalation:
        model = EscalationModel(
            id=escalation.id,
            contract_id=escalation.contract_id,
            triggered_at=escalation.triggered_at,
            resolved_at=escalation.resolved_at,
            resolved_by=escalation.resolved_by,
            status=escalation.status.value,
            reason=escalation.reason,
        )
        with self._session_factory() as session:
            session.add(model)
            session.commit()
        return escalation

    def get_by_id(self, escalation_id: UUID) -> Escalation | None:
        with self._session_factory() as session:
            model = session.get(EscalationModel, escalation_id)
        return _to_entity(model) if model is not None else None

    def get_open(self, contract_id: UUID) -> Escalation | None:
        with self._session_factory() as session:
            model = session.scalar(
                select(EscalationModel).where(
                    EscalationModel.contract_id == contract_id,
                    EscalationModel.status == EscalationStatus.OPEN.value,
                )
            )
        return _to_entity(model) if model is not None else None

    def list_by_contract(self, contract_id: UUID) -> list[Escalation]:
        with self._session_factory() as session:
            models = session.scalars(
                select(EscalationModel)
                .where(EscalationModel.contract_id == contract_id)
                .order_by(EscalationModel.triggered_at.desc())
            ).all()
        return [_to_entity(model) for model in models]

    def list_by_tenant(
        self,
        tenant_id: TenantId,
        *,
        status: EscalationStatus | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Escalation]:
        conditions = [ContractModel.tenant_id == tenant_id.value]
        if status is not None:
            conditions.append(EscalationModel.status == status.value)
        with self._session_factory() as session:
            models = session.scalars(
                select(EscalationModel)
                .join(ContractModel, ContractModel.id == EscalationModel.contract_id)
                .where(*conditions)
                .order_by(EscalationModel.triggered_at.desc())
                .limit(limit)
                .offset(offset)
            ).all()
        return [_to_entity(model) for model in models]

    def count_by_tenant(
        self, tenant_id: TenantId, *, status: EscalationStatus | None = None
    ) -> int:
        conditions = [ContractModel.tenant_id == tenant_id.value]
        if status is not None:
            conditions.append(EscalationModel.status == status.value)
        with self._session_factory() as session:
            total = session.scalar(
                select(func.count())
                .select_from(EscalationModel)
                .join(ContractModel, ContractModel.id == EscalationModel.contract_id)
                .where(*conditions)
            )
        return int(total or 0)

    def update(self, escalation: Escalation) -> Escalation:
        with self._session_factory() as session:
            model = session.get(EscalationModel, escalation.id)
            if model is None:
                raise ResourceNotFoundError("escalation not found")
            model.resolved_at = escalation.resolved_at
            model.resolved_by = escalation.resolved_by
            model.status = escalation.status.value
            session.commit()
        return escalation
