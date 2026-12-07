"""SQLAlchemy notification repository (idempotent unique key, optimistic lock)."""

from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime
from uuid import UUID

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, UniqueConstraint, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column
from sqlalchemy.orm.exc import StaleDataError
from sqlalchemy.types import Uuid

from backend.domain.entities import Notification
from backend.domain.exceptions import ConflictError, ResourceNotFoundError
from backend.domain.value_objects import Channel, NotificationStatus, TenantId
from backend.infrastructure.repositories.base import Base, as_utc
from backend.infrastructure.repositories.sqlalchemy_contract import ContractModel


class NotificationModel(Base):
    __tablename__ = "notification"
    __table_args__ = (
        UniqueConstraint(
            "contract_id",
            "template",
            "scheduled_date",
            name="uq_notification_contract_template_date",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    contract_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("contract.id"), nullable=False, index=True
    )
    template: Mapped[str] = mapped_column(String(20), nullable=False)
    channel: Mapped[str] = mapped_column(String(20), nullable=False)
    scheduled_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=NotificationStatus.SCHEDULED.value
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


def _to_entity(model: NotificationModel) -> Notification:
    return Notification(
        id=model.id,
        contract_id=model.contract_id,
        template=model.template,
        channel=Channel(model.channel),
        scheduled_date=model.scheduled_date,
        status=NotificationStatus(model.status),
        sent_at=as_utc(model.sent_at),
        version=model.version,
    )


class SqlAlchemyNotificationRepository:
    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory

    def create(self, notification: Notification) -> Notification:
        model = NotificationModel(
            id=notification.id,
            contract_id=notification.contract_id,
            template=notification.template,
            channel=notification.channel.value,
            scheduled_date=notification.scheduled_date,
            status=notification.status.value,
            sent_at=notification.sent_at,
            version=notification.version,
        )
        try:
            with self._session_factory() as session:
                session.add(model)
                session.commit()
        except IntegrityError as exc:
            raise ConflictError("notification already exists for contract/template/date") from exc
        return notification

    def get_by_id(self, notification_id: UUID) -> Notification | None:
        with self._session_factory() as session:
            model = session.get(NotificationModel, notification_id)
        return _to_entity(model) if model is not None else None

    def find_by_unique_key(
        self, contract_id: UUID, template: str, scheduled_date: date
    ) -> Notification | None:
        with self._session_factory() as session:
            model = session.scalar(
                select(NotificationModel).where(
                    NotificationModel.contract_id == contract_id,
                    NotificationModel.template == template,
                    NotificationModel.scheduled_date == scheduled_date,
                )
            )
        return _to_entity(model) if model is not None else None

    def upsert(self, notification: Notification) -> Notification:
        """Idempotent insert on (contract_id, template, scheduled_date)."""
        existing = self.find_by_unique_key(
            notification.contract_id, notification.template, notification.scheduled_date
        )
        if existing is not None:
            return existing
        try:
            return self.create(notification)
        except ConflictError:
            raced = self.find_by_unique_key(
                notification.contract_id, notification.template, notification.scheduled_date
            )
            if raced is not None:
                return raced
            raise

    def list_by_contract(self, contract_id: UUID) -> list[Notification]:
        with self._session_factory() as session:
            models = session.scalars(
                select(NotificationModel)
                .where(NotificationModel.contract_id == contract_id)
                .order_by(NotificationModel.scheduled_date.asc())
            ).all()
        return [_to_entity(model) for model in models]

    def list_by_tenant(
        self,
        tenant_id: TenantId,
        *,
        status: NotificationStatus | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Notification]:
        conditions = [ContractModel.tenant_id == tenant_id.value]
        if status is not None:
            conditions.append(NotificationModel.status == status.value)
        with self._session_factory() as session:
            models = session.scalars(
                select(NotificationModel)
                .join(ContractModel, ContractModel.id == NotificationModel.contract_id)
                .where(*conditions)
                .order_by(NotificationModel.scheduled_date.desc())
                .limit(limit)
                .offset(offset)
            ).all()
        return [_to_entity(model) for model in models]

    def count_by_tenant(
        self, tenant_id: TenantId, *, status: NotificationStatus | None = None
    ) -> int:
        conditions = [ContractModel.tenant_id == tenant_id.value]
        if status is not None:
            conditions.append(NotificationModel.status == status.value)
        with self._session_factory() as session:
            total = session.scalar(
                select(func.count())
                .select_from(NotificationModel)
                .join(ContractModel, ContractModel.id == NotificationModel.contract_id)
                .where(*conditions)
            )
        return int(total or 0)

    def daily_counts(self, tenant_id: TenantId, *, since: date) -> list[tuple[date, str, int]]:
        with self._session_factory() as session:
            rows = session.execute(
                select(
                    NotificationModel.scheduled_date,
                    NotificationModel.status,
                    func.count(),
                )
                .join(ContractModel, ContractModel.id == NotificationModel.contract_id)
                .where(
                    ContractModel.tenant_id == tenant_id.value,
                    NotificationModel.scheduled_date >= since,
                )
                .group_by(NotificationModel.scheduled_date, NotificationModel.status)
                .order_by(NotificationModel.scheduled_date.asc())
            ).all()
        return [(row[0], str(row[1]), int(row[2])) for row in rows]

    def list_by_status(
        self, status: NotificationStatus, *, limit: int = 100, offset: int = 0
    ) -> list[Notification]:
        with self._session_factory() as session:
            models = session.scalars(
                select(NotificationModel)
                .where(NotificationModel.status == status.value)
                .order_by(NotificationModel.sent_at.asc())
                .limit(limit)
                .offset(offset)
            ).all()
        return [_to_entity(model) for model in models]

    def update(self, notification: Notification) -> Notification:
        try:
            with self._session_factory() as session:
                model = session.get(NotificationModel, notification.id)
                if model is None:
                    raise ResourceNotFoundError("notification not found")
                if model.version != notification.version:
                    raise ConflictError("notification was modified concurrently; reload and retry")
                model.channel = notification.channel.value
                model.status = notification.status.value
                model.sent_at = notification.sent_at
                session.commit()
                new_version = model.version
        except StaleDataError as exc:
            raise ConflictError("notification was modified concurrently; reload and retry") from exc
        return replace(notification, version=new_version)

    def count_by_channel(self, tenant_id: TenantId, channel: Channel) -> int:
        with self._session_factory() as session:
            total = session.scalar(
                select(func.count())
                .select_from(NotificationModel)
                .join(ContractModel, ContractModel.id == NotificationModel.contract_id)
                .where(
                    ContractModel.tenant_id == tenant_id.value,
                    NotificationModel.channel == channel.value,
                )
            )
        return int(total or 0)

    def delete_older_than(self, cutoff: date, *, dry_run: bool = False) -> int:
        """Retention purge: scheduled_date strictly before cutoff."""
        from sqlalchemy import delete as sql_delete

        with self._session_factory() as session:
            count = int(
                session.scalar(
                    select(func.count())
                    .select_from(NotificationModel)
                    .where(NotificationModel.scheduled_date < cutoff)
                )
                or 0
            )
            if dry_run or count == 0:
                return count
            session.execute(
                sql_delete(NotificationModel).where(NotificationModel.scheduled_date < cutoff)
            )
            session.commit()
        return count
