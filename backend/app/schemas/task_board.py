"""API contracts for tracking an action plan while it is carried out."""

from datetime import datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class TaskState(StrEnum):
    DONE = "done"
    READY = "ready"
    LOCKED = "locked"


class TaskReference(BaseModel):
    id: str
    title: str


class BoardTask(BaseModel):
    """One planned task together with everything derived from progress."""

    id: str
    title: str
    description: str
    priority: str
    estimated_hours: float
    dependencies: list[TaskReference]
    state: TaskState
    blocked_by: list[TaskReference]
    completed_at: datetime | None = None
    addresses: str
    addresses_kind: Literal["claim", "question"] | None = None
    addresses_text: str | None = None
    """The claim or question itself, or None when the run no longer carries it."""
    evidence_ids: list[UUID] = Field(default_factory=list)
    evidence_scope: Literal["claim", "direction"] | None = None
    """A question has no evidence of its own, so it shows its direction's."""


class TaskBoard(BaseModel):
    mission_id: UUID
    plan_id: UUID
    plan_title: str
    progress_percent: int = Field(ge=0, le=100)
    total_count: int = Field(ge=0)
    done_count: int = Field(ge=0)
    ready_count: int = Field(ge=0)
    locked_count: int = Field(ge=0)
    total_hours: float = Field(ge=0)
    remaining_hours: float = Field(ge=0)
    tasks: list[BoardTask]


class TaskUpdate(BaseModel):
    completed: bool
