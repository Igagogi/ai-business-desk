from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class InquiryCreate(BaseModel):
    customer_name: str | None = Field(default=None, max_length=255)
    message: str = Field(min_length=1)


class InquiryResponse(BaseModel):
    id: int
    customer_name: str | None
    message: str
    category: str | None
    priority: str | None
    summary: str | None
    draft_response: str | None
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
