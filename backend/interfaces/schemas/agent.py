"""Agent request/response schemas (Pydantic v2)."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

ReminderTemplate = Literal["T-60", "T-30", "T-14"]


class DecideRequest(BaseModel):
    contract_id: UUID
    template: ReminderTemplate = "T-14"


class AgentDecisionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    contract_id: UUID
    chosen_channel: str
    reasoning: str
    tool_calls: list[dict[str, Any]]
    outcome: str
    prompt_version: str
    llm_model: str
    temperature: float
    llm_base_url: str
    mlflow_run_id: str
    created_at: datetime


class AgentDecisionListResponse(BaseModel):
    items: list[AgentDecisionResponse]
    limit: int
