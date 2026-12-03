"""Pydantic request/response schemas."""
from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, Field, field_validator


class TargetingRules(BaseModel):
    user_ids: Optional[List[str]] = Field(default_factory=list)
    environments: Optional[List[str]] = Field(default_factory=list)


class FlagCreate(BaseModel):
    name: str
    description: str = ""
    enabled: bool = False
    rollout_percentage: int = 0
    targeting_rules: Optional[TargetingRules] = None

    @field_validator("rollout_percentage")
    @classmethod
    def validate_pct(cls, v):
        if not (0 <= v <= 100):
            raise ValueError("rollout_percentage must be between 0 and 100")
        return v


class FlagUpdate(BaseModel):
    description: Optional[str] = None
    enabled: Optional[bool] = None
    rollout_percentage: Optional[int] = None
    targeting_rules: Optional[TargetingRules] = None

    @field_validator("rollout_percentage")
    @classmethod
    def validate_pct(cls, v):
        if v is not None and not (0 <= v <= 100):
            raise ValueError("rollout_percentage must be between 0 and 100")
        return v


class FlagResponse(BaseModel):
    id: int
    name: str
    description: str
    enabled: bool
    rollout_percentage: int
    targeting_rules: TargetingRules
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class EvaluateResponse(BaseModel):
    flag_name: str
    user_id: Optional[str]
    environment: Optional[str]
    enabled: bool
    reason: str
