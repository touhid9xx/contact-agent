"""Inbound webhook schemas (textbee simulator contract)."""

from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class TextbeeInboundRequest(BaseModel):
    contract_id: UUID | None = None
    from_number: str = Field(alias="from", min_length=1)
    text: str = Field(min_length=1)
    message_id: str | None = None

    model_config = {"populate_by_name": True}

    def payload_dict(self) -> dict[str, Any]:
        return self.model_dump(by_alias=True, mode="json", exclude_none=False)


class WebhookResponse(BaseModel):
    status: str
