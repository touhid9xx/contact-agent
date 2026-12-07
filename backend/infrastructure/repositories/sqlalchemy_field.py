"""SQLAlchemy extracted-field repository (PII encrypted at rest)."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column
from sqlalchemy.orm.exc import StaleDataError
from sqlalchemy.types import Uuid

from backend.core.encryption import EncryptedString
from backend.domain.entities import ExtractedField
from backend.domain.exceptions import ConflictError, ResourceNotFoundError
from backend.domain.value_objects import ExtractionMethod, FieldName, TenantId
from backend.infrastructure.repositories.base import Base, as_utc
from backend.infrastructure.repositories.sqlalchemy_contract import ContractModel


class ExtractedFieldModel(Base):
    __tablename__ = "extracted_field"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    contract_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("contract.id"), nullable=False, index=True
    )
    field_name: Mapped[str] = mapped_column(String(20), nullable=False)
    value_encrypted: Mapped[str] = mapped_column(EncryptedString(length=2048), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    method: Mapped[str] = mapped_column(String(20), nullable=False)
    source_span: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    needs_review: Mapped[bool] = mapped_column(nullable=False, default=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )

    __mapper_args__ = {"version_id_col": version}


def _to_entity(model: ExtractedFieldModel) -> ExtractedField:
    return ExtractedField(
        id=model.id,
        contract_id=model.contract_id,
        field_name=FieldName(model.field_name),
        value=model.value_encrypted,
        confidence=model.confidence,
        method=ExtractionMethod(model.method),
        source_span=model.source_span,
        needs_review=model.needs_review,
        version=model.version,
        created_at=as_utc(model.created_at) or model.created_at,
    )


class SqlAlchemyFieldRepository:
    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory

    def create(self, field: ExtractedField) -> ExtractedField:
        model = ExtractedFieldModel(
            id=field.id,
            contract_id=field.contract_id,
            field_name=field.field_name.value,
            value_encrypted=field.value,
            confidence=field.confidence,
            method=field.method.value,
            source_span=field.source_span,
            needs_review=field.needs_review,
            version=field.version,
            created_at=field.created_at,
        )
        with self._session_factory() as session:
            session.add(model)
            session.commit()
        return field

    def get_by_id(self, field_id: UUID) -> ExtractedField | None:
        with self._session_factory() as session:
            model = session.get(ExtractedFieldModel, field_id)
        return _to_entity(model) if model is not None else None

    def list_by_contract(self, contract_id: UUID) -> list[ExtractedField]:
        with self._session_factory() as session:
            models = session.scalars(
                select(ExtractedFieldModel)
                .where(ExtractedFieldModel.contract_id == contract_id)
                .order_by(ExtractedFieldModel.created_at.asc())
            ).all()
        return [_to_entity(model) for model in models]

    def update(self, field: ExtractedField) -> ExtractedField:
        try:
            with self._session_factory() as session:
                model = session.get(ExtractedFieldModel, field.id)
                if model is None:
                    raise ResourceNotFoundError("extracted field not found")
                if model.version != field.version:
                    raise ConflictError("field was modified concurrently; reload and retry")
                model.value_encrypted = field.value
                model.confidence = field.confidence
                model.method = field.method.value
                model.source_span = field.source_span
                model.needs_review = field.needs_review
                session.commit()
                new_version = model.version
        except StaleDataError as exc:
            raise ConflictError("field was modified concurrently; reload and retry") from exc
        return replace(field, version=new_version)

    def count_needs_review_by_tenant(self, tenant_id: TenantId) -> int:
        with self._session_factory() as session:
            total = session.scalar(
                select(func.count())
                .select_from(ExtractedFieldModel)
                .join(ContractModel, ContractModel.id == ExtractedFieldModel.contract_id)
                .where(
                    ContractModel.tenant_id == tenant_id.value,
                    ExtractedFieldModel.needs_review.is_(True),
                )
            )
        return int(total or 0)
