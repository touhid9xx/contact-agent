"""SQLAlchemy audit-log repository."""

from collections.abc import Callable
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import JSON, DateTime, String, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column
from sqlalchemy.types import Uuid

from backend.domain.entities import AuditLog
from backend.domain.value_objects import TenantId
from backend.infrastructure.repositories.base import Base, as_utc


class AuditLogModel(Base):
    __tablename__ = "audit_log"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    actor: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    entity: Mapped[str] = mapped_column(String(128), nullable=False)
    entity_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    before: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


def _to_entity(model: AuditLogModel) -> AuditLog:
    return AuditLog(
        id=model.id,
        tenant_id=TenantId(model.tenant_id),
        actor=model.actor,
        action=model.action,
        entity=model.entity,
        entity_id=model.entity_id,
        before=dict(model.before) if model.before is not None else None,
        after=dict(model.after) if model.after is not None else None,
        request_id=model.request_id,
        timestamp=as_utc(model.timestamp) or model.timestamp,
    )


class SqlAlchemyAuditRepository:
    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory

    def create(self, entry: AuditLog) -> AuditLog:
        model = AuditLogModel(
            id=entry.id,
            tenant_id=entry.tenant_id.value,
            actor=entry.actor,
            action=entry.action,
            entity=entry.entity,
            entity_id=entry.entity_id,
            before=entry.before,
            after=entry.after,
            request_id=entry.request_id,
            timestamp=entry.timestamp,
        )
        with self._session_factory() as session:
            session.add(model)
            session.commit()
        return entry

    def list_by_tenant(
        self, tenant_id: TenantId, *, limit: int = 100, offset: int = 0
    ) -> list[AuditLog]:
        with self._session_factory() as session:
            models = session.scalars(
                select(AuditLogModel)
                .where(AuditLogModel.tenant_id == tenant_id.value)
                .order_by(AuditLogModel.timestamp.desc())
                .limit(limit)
                .offset(offset)
            ).all()
        return [_to_entity(model) for model in models]

    def list_by_entity(self, entity: str, entity_id: UUID) -> list[AuditLog]:
        with self._session_factory() as session:
            models = session.scalars(
                select(AuditLogModel)
                .where(
                    AuditLogModel.entity == entity,
                    AuditLogModel.entity_id == entity_id,
                )
                .order_by(AuditLogModel.timestamp.asc())
            ).all()
        return [_to_entity(model) for model in models]

    def delete_older_than(self, cutoff: datetime, *, dry_run: bool = False) -> int:
        """Retention purge: timestamp strictly before cutoff."""
        from sqlalchemy import delete as sql_delete

        with self._session_factory() as session:
            count = int(
                session.scalar(
                    select(func.count())
                    .select_from(AuditLogModel)
                    .where(AuditLogModel.timestamp < cutoff)
                )
                or 0
            )
            if dry_run or count == 0:
                return count
            session.execute(sql_delete(AuditLogModel).where(AuditLogModel.timestamp < cutoff))
            session.commit()
        return count
