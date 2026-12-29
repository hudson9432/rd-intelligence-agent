"""Task completion persistence operations."""

from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import TaskCompletion


class TaskCompletionRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def completed_at_by_task(self, plan_id: str) -> dict[str, datetime]:
        statement = select(TaskCompletion).where(TaskCompletion.plan_id == plan_id)
        return {
            item.task_id: item.completed_at for item in self.session.scalars(statement)
        }

    def add(self, plan_id: str, task_id: str) -> None:
        self.session.add(TaskCompletion(plan_id=plan_id, task_id=task_id))
        self.session.commit()

    def remove(self, plan_id: str, task_id: str) -> None:
        self.session.execute(
            delete(TaskCompletion).where(
                TaskCompletion.plan_id == plan_id,
                TaskCompletion.task_id == task_id,
            )
        )
        self.session.commit()
