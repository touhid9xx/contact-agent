"""SQLAlchemy agent-decision repository."""

from collections.abc import Callable
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import JSON, DateTime, Float, ForeignKey, String, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column
from sqlalchemy.types import Uuid

from backend.domain.entities import AgentDecision
from backend.domain.value_objects import Channel, TenantId
from backend.infrastructure.repositories.base import Base, as_utc
from backend.infrastructure.repositories.sqlalchemy_contract import ContractModel


class AgentDecisionModel(Base):
    __tablename__ = "agent_decision"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    contract_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("contract.id"), nullable=False, index=True
    )
    chosen_channel: Mapped[str] = mapped_column(String(20), nullable=False)
    reasoning: Mapped[str] = mapped_column(String(4096), nullable=False, default="")
    tool_calls: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    outcome: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    llm_model: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    temperature: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    llm_base_url: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    mlflow_run_id: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


def _to_entity(model: AgentDecisionModel) -> AgentDecision:
    return AgentDecision(
        id=model.id,
        contract_id=model.contract_id,
        chosen_channel=Channel(model.chosen_channel),
        reasoning=model.reasoning,
        tool_calls=list(model.tool_calls or []),
        outcome=model.outcome,
        prompt_version=model.prompt_version,
        llm_model=model.llm_model,
        temperature=model.temperature,
        llm_base_url=model.llm_base_url,
        mlflow_run_id=model.mlflow_run_id,
        created_at=as_utc(model.created_at) or model.created_at,
    )


class SqlAlchemyDecisionRepository:
    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory

    def create(self, decision: AgentDecision) -> AgentDecision:
        model = AgentDecisionModel(
            id=decision.id,
            contract_id=decision.contract_id,
            chosen_channel=decision.chosen_channel.value,
            reasoning=decision.reasoning,
            tool_calls=decision.tool_calls,
            outcome=decision.outcome,
            prompt_version=decision.prompt_version,
            llm_model=decision.llm_model,
            temperature=decision.temperature,
            llm_base_url=decision.llm_base_url,
            mlflow_run_id=decision.mlflow_run_id,
            created_at=decision.created_at,
        )
        with self._session_factory() as session:
            session.add(model)
            session.commit()
        return decision

    def list_by_contract(self, contract_id: UUID) -> list[AgentDecision]:
        with self._session_factory() as session:
            models = session.scalars(
                select(AgentDecisionModel)
                .where(AgentDecisionModel.contract_id == contract_id)
                .order_by(AgentDecisionModel.created_at.desc())
            ).all()
        return [_to_entity(model) for model in models]

    def list_recent(self, tenant_id: TenantId, limit: int = 50) -> list[AgentDecision]:
        with self._session_factory() as session:
            models = session.scalars(
                select(AgentDecisionModel)
                .join(ContractModel, ContractModel.id == AgentDecisionModel.contract_id)
                .where(ContractModel.tenant_id == tenant_id.value)
                .order_by(AgentDecisionModel.created_at.desc())
                .limit(limit)
            ).all()
        return [_to_entity(model) for model in models]
