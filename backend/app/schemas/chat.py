from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=3, max_length=100)
    message: str = Field(..., min_length=1)
    user_id: int | None = None


class ChatResponse(BaseModel):
    session_id: str
    message: str
    state: dict[str, Any]
