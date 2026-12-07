"""SQLAlchemy contract repository (tenant-scoped, optimistic locking)."""

from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, UniqueConstraint, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column
from sqlalchemy.orm.exc import StaleDataError
from sqlalchemy.types import Uuid

from backend.domain.entities import Contract
from backend.domain.exceptions import ConflictError, ResourceNotFoundError
from backend.domain.value_objects import ContractStatus, TenantId
from backend.infrastructure.repositories.base import Base, as_utc


class ContractModel(Base):
    __tablename__ = "contract"
    __table_args__ = (UniqueConstraint("tenant_id", "pdf_sha256", name="uq_contract_tenant_hash"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    uploaded_by: Mapped[UUID] = mapped_column(Uuid, ForeignKey("user.id"), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=ContractStatus.UPLOADED.value
    )
    pdf_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    pdf_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __mapper_args__ = {"version_id_col": version}


def _list_conditions(
    tenant_id: TenantId, status: ContractStatus | None, include_deleted: bool
) -> list[Any]:
    conditions: list[Any] = [ContractModel.tenant_id == tenant_id.value]
    if status is not None:
        conditions.append(ContractModel.status == status.value)
    elif not include_deleted:
        conditions.append(ContractModel.status != ContractStatus.DELETED.value)
    return conditions


def _to_entity(model: ContractModel) -> Contract:
    return Contract(
        id=model.id,
        tenant_id=TenantId(model.tenant_id),
        uploaded_by=model.uploaded_by,
        status=ContractStatus(model.status),
        pdf_sha256=model.pdf_sha256,
        pdf_path=model.pdf_path,
        start_date=model.start_date,
        end_date=model.end_date,
        version=model.version,
        created_at=as_utc(model.created_at) or model.created_at,
        updated_at=as_utc(model.updated_at) or model.updated_at,
    )


class SqlAlchemyContractRepository:
    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory

    def create(self, contract: Contract) -> Contract:
        model = ContractModel(
            id=contract.id,
            tenant_id=contract.tenant_id.value,
            uploaded_by=contract.uploaded_by,
            status=contract.status.value,
            pdf_sha256=contract.pdf_sha256,
            pdf_path=contract.pdf_path,
            start_date=contract.start_date,
            end_date=contract.end_date,
            version=contract.version,
            created_at=contract.created_at,
            updated_at=contract.updated_at,
        )
        try:
            with self._session_factory() as session:
                session.add(model)
                session.commit()
        except IntegrityError as exc:
            raise ConflictError("contract with this pdf hash already exists for tenant") from exc
        return contract

    def get_by_id(self, tenant_id: TenantId, contract_id: UUID) -> Contract | None:
        with self._session_factory() as session:
            model = session.scalar(
                select(ContractModel).where(
                    ContractModel.tenant_id == tenant_id.value,
                    ContractModel.id == contract_id,
                )
            )
        return _to_entity(model) if model is not None else None

    def get_by_id_any_tenant(self, contract_id: UUID) -> Contract | None:
        with self._session_factory() as session:
            model = session.get(ContractModel, contract_id)
        return _to_entity(model) if model is not None else None

    def get_by_hash(self, tenant_id: TenantId, pdf_sha256: str) -> Contract | None:
        with self._session_factory() as session:
            model = session.scalar(
                select(ContractModel).where(
                    ContractModel.tenant_id == tenant_id.value,
                    ContractModel.pdf_sha256 == pdf_sha256,
                )
            )
        return _to_entity(model) if model is not None else None

    def list_by_tenant(
        self,
        tenant_id: TenantId,
        *,
        status: ContractStatus | None = None,
        limit: int = 100,
        offset: int = 0,
        include_deleted: bool = False,
    ) -> list[Contract]:
        conditions = _list_conditions(tenant_id, status, include_deleted)
        with self._session_factory() as session:
            models = session.scalars(
                select(ContractModel)
                .where(*conditions)
                .order_by(ContractModel.created_at.desc())
                .limit(limit)
                .offset(offset)
            ).all()
        return [_to_entity(model) for model in models]

    def count_by_tenant(
        self,
        tenant_id: TenantId,
        *,
        status: ContractStatus | None = None,
        include_deleted: bool = False,
    ) -> int:
        conditions = _list_conditions(tenant_id, status, include_deleted)
        with self._session_factory() as session:
            total = session.scalar(
                select(func.count()).select_from(ContractModel).where(*conditions)
            )
        return int(total or 0)

    def list_by_status(
        self, status: ContractStatus, *, limit: int = 100, offset: int = 0
    ) -> list[Contract]:
        with self._session_factory() as session:
            models = session.scalars(
                select(ContractModel)
                .where(ContractModel.status == status.value)
                .order_by(ContractModel.created_at.asc())
                .limit(limit)
                .offset(offset)
            ).all()
        return [_to_entity(model) for model in models]

    def update(self, contract: Contract) -> Contract:
        try:
            with self._session_factory() as session:
                model = session.get(ContractModel, contract.id)
                if model is None or model.tenant_id != contract.tenant_id.value:
                    raise ResourceNotFoundError("contract not found")
                if model.version != contract.version:
                    raise ConflictError("contract was modified concurrently; reload and retry")
                model.status = contract.status.value
                model.start_date = contract.start_date
                model.end_date = contract.end_date
                model.updated_at = contract.updated_at
                session.commit()
                new_version = model.version
        except StaleDataError as exc:
            raise ConflictError("contract was modified concurrently; reload and retry") from exc
        return replace(contract, version=new_version)

    def delete(self, contract_id: UUID) -> bool:
        """Hard-erase contract + children in one transaction (GDPR/retention).

        Child models are imported lazily: several sibling repositories
        import ContractModel from this module, so module-level imports
        here would cycle.
        """
        from sqlalchemy import delete as sql_delete

        from backend.infrastructure.repositories.sqlalchemy_consent import CustomerConsentModel
        from backend.infrastructure.repositories.sqlalchemy_decision import AgentDecisionModel
        from backend.infrastructure.repositories.sqlalchemy_escalation import EscalationModel
        from backend.infrastructure.repositories.sqlalchemy_field import ExtractedFieldModel
        from backend.infrastructure.repositories.sqlalchemy_notification import (
            NotificationModel,
        )
        from backend.infrastructure.repositories.sqlalchemy_response import CustomerResponseModel
        from backend.infrastructure.repositories.sqlalchemy_voice import VoiceCallModel

        with self._session_factory() as session:
            exists = session.get(ContractModel, contract_id) is not None
            if not exists:
                return False
            for model in (
                ExtractedFieldModel,
                NotificationModel,
                CustomerResponseModel,
                CustomerConsentModel,
                AgentDecisionModel,
                EscalationModel,
                VoiceCallModel,
            ):
                session.execute(sql_delete(model).where(model.contract_id == contract_id))
            session.execute(sql_delete(ContractModel).where(ContractModel.id == contract_id))
            session.commit()
        return True
