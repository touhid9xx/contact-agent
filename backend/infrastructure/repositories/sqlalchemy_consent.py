"""SQLAlchemy customer-consent repository."""

from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column
from sqlalchemy.types import Uuid

from backend.domain.entities import CustomerConsent
from backend.domain.exceptions import ResourceNotFoundError
from backend.domain.value_objects import Channel
from backend.infrastructure.repositories.base import Base, as_utc


class CustomerConsentModel(Base):
    __tablename__ = "customer_consent"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    contract_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("contract.id"), nullable=False, index=True
    )
    channel: Mapped[str] = mapped_column(String(20), nullable=False)
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False, default="")


def _to_entity(model: CustomerConsentModel) -> CustomerConsent:
    return CustomerConsent(
        id=model.id,
        contract_id=model.contract_id,
        channel=Channel(model.channel),
        granted_at=as_utc(model.granted_at) or model.granted_at,
        revoked_at=as_utc(model.revoked_at),
        ip_address=model.ip_address,
    )


class SqlAlchemyConsentRepository:
    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory

    def create(self, consent: CustomerConsent) -> CustomerConsent:
        model = CustomerConsentModel(
            id=consent.id,
            contract_id=consent.contract_id,
            channel=consent.channel.value,
            granted_at=consent.granted_at,
            revoked_at=consent.revoked_at,
            ip_address=consent.ip_address,
        )
        with self._session_factory() as session:
            session.add(model)
            session.commit()
        return consent

    def get_active(self, contract_id: UUID, channel: Channel) -> CustomerConsent | None:
        with self._session_factory() as session:
            model = session.scalar(
                select(CustomerConsentModel)
                .where(
                    CustomerConsentModel.contract_id == contract_id,
                    CustomerConsentModel.channel == channel.value,
                    CustomerConsentModel.revoked_at.is_(None),
                )
                .order_by(CustomerConsentModel.granted_at.desc())
            )
        return _to_entity(model) if model is not None else None

    def list_by_contract(self, contract_id: UUID) -> list[CustomerConsent]:
        with self._session_factory() as session:
            models = session.scalars(
                select(CustomerConsentModel)
                .where(CustomerConsentModel.contract_id == contract_id)
                .order_by(CustomerConsentModel.granted_at.asc())
            ).all()
        return [_to_entity(model) for model in models]

    def update(self, consent: CustomerConsent) -> CustomerConsent:
        with self._session_factory() as session:
            model = session.get(CustomerConsentModel, consent.id)
            if model is None:
                raise ResourceNotFoundError("consent not found")
            model.revoked_at = consent.revoked_at
            session.commit()
        return consent
