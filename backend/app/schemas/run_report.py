"""Timing and anomalies of one workflow run, read back from its events."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class StageTiming(BaseModel):
    stage: str
    rounds: int = Field(ge=1)
    seconds: float = Field(ge=0)


class RunAnomaly(BaseModel):
    severity: Literal["warning", "error"]
    event_type: str
    stage: str
    message: str
    occurred_at: datetime


class RunReport(BaseModel):
    outcome: Literal["completed", "failed", "unfinished"]
    total_seconds: float = Field(ge=0)
    stages: list[StageTiming] = Field(default_factory=list)
    anomalies: list[RunAnomaly] = Field(default_factory=list)
