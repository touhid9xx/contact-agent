"""SQLAlchemy voice-call repository.

Ahead of the §5 module map (which stops at audit): the VoiceCall entity and
its table land in B3 so the schema is complete; B10 extends this adapter
with call lifecycle operations.
"""

from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column
from sqlalchemy.types import Uuid

from backend.domain.entities import VoiceCall
from backend.domain.value_objects import AmdResult, TenantId
from backend.infrastructure.repositories.base import Base, as_utc
from backend.infrastructure.repositories.sqlalchemy_contract import ContractModel


class VoiceCallModel(Base):
    __tablename__ = "voice_call"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    contract_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("contract.id"), nullable=False, index=True
    )
    call_id: Mapped[str] = mapped_column(String(256), nullable=False, unique=True)
    amd_result: Mapped[str] = mapped_column(String(32), nullable=False)
    tts_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    recording_path: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    dnc_checked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    consent_checked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


def _to_entity(model: VoiceCallModel) -> VoiceCall:
    return VoiceCall(
        id=model.id,
        contract_id=model.contract_id,
        call_id=model.call_id,
        amd_result=AmdResult(model.amd_result),
        tts_used=model.tts_used,
        duration_seconds=model.duration_seconds,
        recording_path=model.recording_path,
        dnc_checked=model.dnc_checked,
        consent_checked=model.consent_checked,
        created_at=as_utc(model.created_at) or model.created_at,
    )


class SqlAlchemyVoiceRepository:
    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory

    def create(self, call: VoiceCall) -> VoiceCall:
        model = VoiceCallModel(
            id=call.id,
            contract_id=call.contract_id,
            call_id=call.call_id,
            amd_result=call.amd_result.value,
            tts_used=call.tts_used,
            duration_seconds=call.duration_seconds,
            recording_path=call.recording_path,
            dnc_checked=call.dnc_checked,
            consent_checked=call.consent_checked,
            created_at=call.created_at,
        )
        with self._session_factory() as session:
            session.add(model)
            session.commit()
        return call

    def get_by_call_id(self, call_id: str) -> VoiceCall | None:
        with self._session_factory() as session:
            model = session.scalar(select(VoiceCallModel).where(VoiceCallModel.call_id == call_id))
        return _to_entity(model) if model is not None else None

    def list_by_contract(self, contract_id: UUID) -> list[VoiceCall]:
        with self._session_factory() as session:
            models = session.scalars(
                select(VoiceCallModel)
                .where(VoiceCallModel.contract_id == contract_id)
                .order_by(VoiceCallModel.created_at.desc())
            ).all()
        return [_to_entity(model) for model in models]

    def list_by_tenant(self, tenant_id: TenantId, *, limit: int = 100) -> list[VoiceCall]:
        with self._session_factory() as session:
            models = session.scalars(
                select(VoiceCallModel)
                .join(ContractModel, ContractModel.id == VoiceCallModel.contract_id)
                .where(ContractModel.tenant_id == tenant_id.value)
                .order_by(VoiceCallModel.created_at.desc())
                .limit(limit)
            ).all()
        return [_to_entity(model) for model in models]
