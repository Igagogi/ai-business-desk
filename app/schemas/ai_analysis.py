from typing import Literal

from pydantic import BaseModel, Field


class AIAnalysisResult(BaseModel):
    category: str = Field(min_length=1)
    priority: Literal["low", "medium", "high"]
    summary: str = Field(min_length=1)
    draft_response: str = Field(min_length=1)
