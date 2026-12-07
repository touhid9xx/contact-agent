"""Voice call request/response schemas (Pydantic v2)."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

ReminderTemplate = Literal["T-60", "T-30", "T-14"]


class VoiceCallRequest(BaseModel):
    contract_id: UUID
    template: ReminderTemplate = "T-14"


class VoiceCallResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    contract_id: UUID
    call_id: str
    amd_result: str
    tts_used: bool
    duration_seconds: int
    recording_path: str
    dnc_checked: bool
    consent_checked: bool
    created_at: datetime


class VoiceCallListResponse(BaseModel):
    items: list[VoiceCallResponse]
