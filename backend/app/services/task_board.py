"""Track an action plan while someone carries it out.

Joins three things that already exist: the stored plan, the completed tasks,
and the claims and evidence the plan was built from. The rules about what may
be completed live in `app.services.task_graph`; this module loads and saves.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.agents.action import open_items_for
from app.repositories.agent_event import AgentEventRepository
from app.repositories.task_completion import TaskCompletionRepository
from app.schemas.action_plan import ActionPlan
from app.schemas.agent_event import AgentEventCreate
from app.schemas.analysis import PocCandidate
from app.schemas.mission_workspace import MissionWorkspace
from app.schemas.task_board import (
    BoardTask,
    TaskBoard,
    TaskReference,
    TaskState,
)
from app.services.mission_workspace import MissionWorkspaceService
from app.services.task_graph import TaskGraph


class ActionPlanNotAvailableError(LookupError):
    """Raised when the mission's current run has no plan to carry out."""

    def __init__(self, mission_id: UUID | str) -> None:
        super().__init__(f"Mission {mission_id} has no action plan to track")


class TaskBoardService:
    def __init__(self, session: Session) -> None:
        self.workspaces = MissionWorkspaceService(session)
        self.completions = TaskCompletionRepository(session)
        self.events = AgentEventRepository(session)

    def get(self, mission_id: UUID | str) -> TaskBoard:
        return self.for_workspace(self.workspaces.get(mission_id))

    def for_workspace(self, workspace: MissionWorkspace) -> TaskBoard:
        plan = _require_plan(workspace)
        return _build_board(
            plan,
            _graph_for(plan),
            self.completions.completed_at_by_task(str(plan.id)),
            _selected_candidate(workspace),
        )

    def set_completed(
        self, mission_id: UUID | str, task_id: str, *, completed: bool
    ) -> TaskBoard:
        """Finish or reopen one task, refusing anything out of order."""

        workspace = self.workspaces.get(mission_id)
        plan = _require_plan(workspace)
        graph = _graph_for(plan)
        plan_id = str(plan.id)
        before = frozenset(self.completions.completed_at_by_task(plan_id))
        after = (
            graph.complete(task_id, before)
            if completed
            else graph.reopen(task_id, before)
        )

        if after != before:
            if completed:
                self.completions.add(plan_id, task_id)
            else:
                self.completions.remove(plan_id, task_id)
            title = next(task.title for task in plan.tasks_json if task.id == task_id)
            progress = graph.progress_percent(after)
            self.events.save(
                AgentEventCreate(
                    mission_id=plan.mission_id,
                    agent_name="user",
                    event_type="task_completed" if completed else "task_reopened",
                    message=(
                        f"{'Completed' if completed else 'Reopened'} task "
                        f"'{title}'; plan progress is now {progress}%."
                    ),
                    metadata={
                        "task_id": task_id,
                        "task_title": title,
                        "progress_percent": progress,
                    },
                )
            )
        return self.for_workspace(workspace)


def _require_plan(workspace: MissionWorkspace) -> ActionPlan:
    if workspace.action_plan is None:
        raise ActionPlanNotAvailableError(workspace.mission.id)
    return workspace.action_plan


def _graph_for(plan: ActionPlan) -> TaskGraph:
    return TaskGraph(
        [task.id for task in plan.tasks_json],
        {task.id: task.dependencies for task in plan.tasks_json},
    )


def _selected_candidate(workspace: MissionWorkspace) -> PocCandidate | None:
    summary = workspace.summary
    if summary is None or summary.decision is None:
        return None
    return next(
        (
            candidate
            for candidate in summary.poc_candidates
            if candidate.direction_id == summary.decision.selected_direction_id
        ),
        None,
    )


def _build_board(
    plan: ActionPlan,
    graph: TaskGraph,
    completed_at: dict[str, datetime],
    candidate: PocCandidate | None,
) -> TaskBoard:
    titles = {task.id: task.title for task in plan.tasks_json}
    open_items = open_items_for(candidate) if candidate else {}
    claims = (
        {claim.claim_id: claim for claim in candidate.claim_assessments}
        if candidate
        else {}
    )

    def references(task_ids: list[str]) -> list[TaskReference]:
        return [TaskReference(id=item, title=titles[item]) for item in task_ids]

    tasks: list[BoardTask] = []
    for task in plan.tasks_json:
        kind, scope, evidence_ids = None, None, []
        if task.addresses in claims:
            claim = claims[task.addresses]
            kind, scope = "claim", "claim"
            evidence_ids = list(
                dict.fromkeys(
                    [*claim.supporting_evidence_ids, *claim.opposing_evidence_ids]
                )
            )
        elif candidate is not None and task.addresses in open_items:
            kind, scope = "question", "direction"
            evidence_ids = list(candidate.evidence_ids)
        tasks.append(
            BoardTask(
                **task.model_dump(exclude={"dependencies", "status"}),
                dependencies=references(task.dependencies),
                state=graph.state_of(task.id, completed_at),
                blocked_by=references(graph.blocked_by(task.id, completed_at)),
                completed_at=completed_at.get(task.id),
                addresses_kind=kind,
                addresses_text=open_items.get(task.addresses),
                evidence_ids=evidence_ids,
                evidence_scope=scope,
            )
        )

    def count(state: TaskState) -> int:
        return sum(task.state is state for task in tasks)

    return TaskBoard(
        mission_id=plan.mission_id,
        plan_id=plan.id,
        plan_title=plan.title,
        progress_percent=graph.progress_percent(completed_at),
        total_count=len(tasks),
        done_count=count(TaskState.DONE),
        ready_count=count(TaskState.READY),
        locked_count=count(TaskState.LOCKED),
        total_hours=sum(task.estimated_hours for task in tasks),
        remaining_hours=sum(
            task.estimated_hours for task in tasks if task.state is not TaskState.DONE
        ),
        tasks=tasks,
    )
