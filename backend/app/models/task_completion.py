"""Completed tasks of a stored action plan."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import UTCDateTime
from app.models.mixins import UUIDPrimaryKeyMixin, utc_now

if TYPE_CHECKING:
    from app.models.action_plan import ActionPlan


class TaskCompletion(UUIDPrimaryKeyMixin, Base):
    """A row exists exactly while the task counts as done.

    Ready and locked are derived from the plan's dependencies, so storing them
    here would only create a second copy that could go stale.
    """

    __tablename__ = "task_completions"
    __table_args__ = (
        UniqueConstraint("plan_id", "task_id", name="uq_task_completion_plan_task"),
    )

    plan_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("action_plans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    task_id: Mapped[str] = mapped_column(String(200), nullable=False)
    completed_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utc_now, nullable=False
    )

    plan: Mapped[ActionPlan] = relationship(back_populates="completions")
