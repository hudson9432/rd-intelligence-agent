"""Stage timing and anomalies are read back from events alone."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.schemas.agent_event import AgentEvent
from app.services.run_report import build_run_report

START = datetime(2026, 12, 28, tzinfo=UTC)


def events(*items: tuple[float, str, str], **metadata) -> list[AgentEvent]:
    mission_id = uuid4()
    return [
        AgentEvent(
            id=uuid4(),
            mission_id=mission_id,
            agent_name=agent,
            event_type=event_type,
            message=event_type,
            metadata=metadata,
            created_at=START + timedelta(seconds=offset),
        )
        for offset, agent, event_type in items
    ]


def test_time_before_an_event_belongs_to_the_stage_that_emitted_it() -> None:
    report = build_run_report(
        events(
            (0, "orchestrator", "workflow_started"),
            (2, "search", "queries_generated"),
            (3, "search", "sources_retrieved"),
            (7, "evidence", "evidence_extracted"),
            (8, "analysis", "handoff_produced"),
            (8, "orchestrator", "targeted_research_started"),
            (9, "search", "queries_generated"),
            (10, "search", "sources_retrieved"),
            (11, "orchestrator", "workflow_completed"),
            # Task tracking happens after the run and must not count.
            (900, "user", "task_completed"),
        ),
        run_started_at=START,
    )

    assert report.outcome == "completed"
    assert report.total_seconds == 11
    timings = {item.stage: (item.rounds, item.seconds) for item in report.stages}
    assert timings == {"search": (2, 5), "evidence": (1, 4), "analysis": (1, 1)}
    assert report.anomalies == []


def test_a_failure_is_attributed_to_the_stage_that_caused_it() -> None:
    report = build_run_report(
        events(
            (0, "orchestrator", "workflow_started"),
            (1, "search", "source_unavailable"),
            (4, "orchestrator", "workflow_failed"),
            failed_stage="evidence",
        ),
        run_started_at=START,
    )

    assert report.outcome == "failed"
    assert [(item.severity, item.stage) for item in report.anomalies] == [
        ("warning", "search"),
        ("error", "evidence"),
    ]


def test_only_the_current_run_is_reported() -> None:
    assert build_run_report([], run_started_at=None) is None
    earlier = events((-50, "orchestrator", "workflow_failed"))
    assert build_run_report(earlier, run_started_at=START) is None
