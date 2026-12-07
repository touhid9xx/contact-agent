"""SQLAlchemy customer-response repository."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import JSON, DateTime, ForeignKey, String, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column
from sqlalchemy.types import Uuid

from backend.domain.entities import CustomerResponse
from backend.domain.value_objects import Channel
from backend.infrastructure.repositories.base import Base, as_utc


class CustomerResponseModel(Base):
    __tablename__ = "customer_response"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    contract_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("contract.id"), nullable=False, index=True
    )
    channel: Mapped[str] = mapped_column(String(20), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )


def _to_entity(model: CustomerResponseModel) -> CustomerResponse:
    return CustomerResponse(
        id=model.id,
        contract_id=model.contract_id,
        channel=Channel(model.channel),
        payload=dict(model.payload or {}),
        received_at=as_utc(model.received_at) or model.received_at,
    )


class SqlAlchemyResponseRepository:
    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory

    def create(self, response: CustomerResponse) -> CustomerResponse:
        model = CustomerResponseModel(
            id=response.id,
            contract_id=response.contract_id,
            channel=response.channel.value,
            payload=response.payload,
            received_at=response.received_at,
        )
        with self._session_factory() as session:
            session.add(model)
            session.commit()
        return response

    def list_by_contract(self, contract_id: UUID) -> list[CustomerResponse]:
        with self._session_factory() as session:
            models = session.scalars(
                select(CustomerResponseModel)
                .where(CustomerResponseModel.contract_id == contract_id)
                .order_by(CustomerResponseModel.received_at.asc())
            ).all()
        return [_to_entity(model) for model in models]
