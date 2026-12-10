from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class SignalBreakdown(BaseModel):
    lexical: int = 0
    email: int = 0
    credential: int = 0
    telemetry: int = 0
    synergy: int = 0
    dampened: bool = False
    reasons: list[str] = Field(default_factory=list)


class ItemBase(BaseModel):
    username: str = Field(min_length=1)
    email: str = Field(min_length=1)
    password: str = Field(min_length=1)


class ItemCreate(ItemBase):
    pass


class ReviewUpdate(BaseModel):
    verdict: str = Field(min_length=1)
    review_status: str = Field(default="OVERRIDDEN")


class Item(ItemBase):
    id: int
    verdict: str = "AUTHENTIC"
    risk_score: int = 0
    matched_username: Optional[str] = None
    matched_account_id: Optional[int] = None
    signals: SignalBreakdown = Field(default_factory=SignalBreakdown)
    review_status: str = "AUTO"
    client_ip: str = "unknown"
    user_agent: str = "unknown"
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
