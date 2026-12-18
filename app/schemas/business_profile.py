from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class BusinessProfileUpdate(BaseModel):
    company_name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    industry: str | None = None
    services: str | None = None
    pricing: str | None = None
    working_hours: str | None = None
    policies: str | None = None
    faq: str | None = None
    communication_style: str | None = None


class BusinessProfileResponse(BaseModel):
    id: int
    company_name: str
    description: str | None
    industry: str | None
    services: str | None
    pricing: str | None
    working_hours: str | None
    policies: str | None
    faq: str | None
    communication_style: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
