"""Dashboard KPI response schema (Pydantic v2)."""

from pydantic import BaseModel


class DashboardKpisResponse(BaseModel):
    contracts_by_status: dict[str, int]
    notifications_by_status: dict[str, int]
    notifications_by_channel: dict[str, int]
    escalations_by_status: dict[str, int]
    agent_decisions_total: int
    agent_decisions_llm: int
    agent_decisions_fallback: int
    voice_calls_by_amd: dict[str, int]
    fields_needs_review: int
