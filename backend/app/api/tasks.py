"""Task tracking and export endpoints for a mission's action plan."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Response, status

from app.api.dependencies import DatabaseSession
from app.core.config import get_settings
from app.schemas.task_board import TaskBoard, TaskUpdate
from app.services.export import render_markdown_report, render_tasks_csv
from app.services.mission import MissionNotFoundError
from app.services.mission_workspace import MissionWorkspaceService
from app.services.run_report import build_run_report
from app.services.task_board import ActionPlanNotAvailableError, TaskBoardService
from app.services.task_graph import (
    DependentTasksCompletedError,
    InvalidTaskGraphError,
    TaskLockedError,
    UnknownTaskError,
)

router = APIRouter(prefix="/missions/{mission_id}", tags=["tasks"])

_ERRORS: dict[type[Exception], tuple[int, str]] = {
    MissionNotFoundError: (status.HTTP_404_NOT_FOUND, "mission_not_found"),
    ActionPlanNotAvailableError: (
        status.HTTP_404_NOT_FOUND,
        "action_plan_not_available",
    ),
    UnknownTaskError: (status.HTTP_404_NOT_FOUND, "task_not_found"),
    TaskLockedError: (status.HTTP_409_CONFLICT, "task_locked"),
    DependentTasksCompletedError: (
        status.HTTP_409_CONFLICT,
        "dependent_tasks_completed",
    ),
    InvalidTaskGraphError: (status.HTTP_409_CONFLICT, "invalid_task_graph"),
}


def _http_error(error: Exception) -> HTTPException:
    status_code, code = _ERRORS[type(error)]
    detail: dict[str, object] = {"code": code, "message": str(error)}
    if isinstance(error, TaskLockedError):
        detail["task_ids"] = error.blocked_by
    elif isinstance(error, DependentTasksCompletedError):
        detail["task_ids"] = error.dependents
    return HTTPException(status_code=status_code, detail=detail)


@router.get("/tasks", response_model=TaskBoard)
def get_task_board(mission_id: UUID, session: DatabaseSession) -> TaskBoard:
    try:
        return TaskBoardService(session).get(mission_id)
    except tuple(_ERRORS) as error:
        raise _http_error(error) from error


@router.patch("/tasks/{task_id}", response_model=TaskBoard)
def update_task(
    mission_id: UUID, task_id: str, payload: TaskUpdate, session: DatabaseSession
) -> TaskBoard:
    """Finish or reopen a task. Work out of order is refused with 409."""

    try:
        return TaskBoardService(session).set_completed(
            mission_id, task_id, completed=payload.completed
        )
    except tuple(_ERRORS) as error:
        raise _http_error(error) from error


@router.get("/export/tasks.csv")
def export_tasks(mission_id: UUID, session: DatabaseSession) -> Response:
    try:
        board = TaskBoardService(session).get(mission_id)
    except tuple(_ERRORS) as error:
        raise _http_error(error) from error
    return _download(render_tasks_csv(board), "text/csv", f"tasks-{mission_id}.csv")


@router.get("/export/report.md")
def export_report(mission_id: UUID, session: DatabaseSession) -> Response:
    try:
        workspace = MissionWorkspaceService(session).get(mission_id)
        board = (
            TaskBoardService(session).for_workspace(workspace)
            if workspace.action_plan
            else None
        )
    except tuple(_ERRORS) as error:
        raise _http_error(error) from error
    content = render_markdown_report(
        workspace,
        board=board,
        run_report=build_run_report(
            workspace.events, run_started_at=workspace.run_started_at
        ),
        offline=get_settings().uses_mock_llm,
    )
    return _download(content, "text/markdown", f"report-{mission_id}.md")


def _download(content: str, media_type: str, filename: str) -> Response:
    return Response(
        content=content.encode("utf-8"),
        media_type=f"{media_type}; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
