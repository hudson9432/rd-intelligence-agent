"""Offline demo status and the one-click sample mission."""

from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from pydantic import BaseModel

from app.api.dependencies import DatabaseSession
from app.core.config import get_settings
from app.schemas.research_mission import ResearchMissionCreate
from app.schemas.workflow import WorkflowRunAccepted
from app.services.workflow import WorkflowService, run_workflow_in_background

router = APIRouter(prefix="/demo", tags=["demo"])

# Offline relevance is lexical overlap with English sources, so the goal
# carries its English form; the Chinese alone would only match on "RAG".
SAMPLE_MISSION = ResearchMissionCreate(
    title="RAG 問答系統可靠性評估",
    goal=(
        "檢索增強生成（RAG）技術是否足夠可靠，可以應用於問答系統？"
        "（Is retrieval augmented generation reliable enough for "
        "question answering?）"
    ),
)


class DemoStatus(BaseModel):
    """What the UI needs to label the running mode honestly."""

    demo_mode: bool
    mock_llm: bool
    frozen_sources: bool
    sample: ResearchMissionCreate


@router.get("", response_model=DemoStatus)
def get_demo_status() -> DemoStatus:
    settings = get_settings()
    return DemoStatus(
        demo_mode=settings.demo_mode,
        mock_llm=settings.uses_mock_llm,
        frozen_sources=settings.uses_frozen_sources,
        sample=SAMPLE_MISSION,
    )


@router.post(
    "/missions",
    response_model=WorkflowRunAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_sample_mission(
    background_tasks: BackgroundTasks, session: DatabaseSession
) -> WorkflowRunAccepted:
    """Create the sample mission and start it, in Demo Mode only.

    Outside Demo Mode the same click could spend real provider quota under a
    label that promises an offline example.
    """

    if not get_settings().demo_mode:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "demo_mode_disabled",
                "message": "Set DEMO_MODE=true to run the offline sample.",
            },
        )
    service = WorkflowService(session)
    mission = service.missions.create(SAMPLE_MISSION)
    claimed_id = service.claim_run(mission.id)
    background_tasks.add_task(run_workflow_in_background, claimed_id)
    return WorkflowRunAccepted(
        mission_id=claimed_id,
        mission_url=f"/missions/{claimed_id}",
        events_url=f"/missions/{claimed_id}/events",
        result_url=f"/missions/{claimed_id}/result",
    )
