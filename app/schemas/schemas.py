from datetime import datetime
from decimal import Decimal
from typing import Optional, List

from pydantic import BaseModel, Field, ConfigDict


# ---- Sessions ----

class SessionCreate(BaseModel):
    title: Optional[str] = None
    model: Optional[str] = None


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: Optional[str]
    model: str
    status: str
    created_at: datetime


# ---- Messages ----

class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    model: Optional[str] = None  # optional per-message override; falls back to session.model


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: str
    content: str
    model: Optional[str]
    prompt_tokens: Optional[int]
    completion_tokens: Optional[int]
    total_tokens: Optional[int]
    cost_usd: Optional[Decimal]
    created_at: datetime


class SendMessageResponse(BaseModel):
    session_id: str
    user_message: MessageOut
    assistant_message: MessageOut
    session_total_cost_usd: Decimal
    session_total_tokens: int


# ---- Session detail (history + accumulated cost) ----

class SessionDetailOut(BaseModel):
    id: str
    title: Optional[str]
    model: str
    status: str
    created_at: datetime
    messages: List[MessageOut]
    total_cost_usd: Decimal
    total_tokens: int
