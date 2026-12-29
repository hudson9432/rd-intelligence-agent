"""Derive stage timing and anomalies from a run's persisted events.

A stage emits its events when it finishes, so the time leading up to an event
belongs to the stage that emitted it. No separate timer is needed, and the
figures stay available for any run that was ever recorded.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from app.schemas.agent_event import AgentEvent
from app.schemas.run_report import RunAnomaly, RunReport, StageTiming

STAGES = ("search", "evidence", "analysis", "decision", "action")
_TERMINAL = {"workflow_completed": "completed", "workflow_failed": "failed"}
_ANOMALIES = {
    "source_unavailable": "warning",
    "research_budget_exhausted": "warning",
    "action_plan_skipped": "warning",
    "workflow_failed": "error",
}
#: Event that marks one finished pass through a stage that may repeat.
_ROUND_EVENTS = {
    "search": "sources_retrieved",
    "evidence": "evidence_extracted",
    "analysis": "handoff_produced",
}


def build_run_report(
    events: Sequence[AgentEvent], *, run_started_at: datetime | None
) -> RunReport | None:
    """Summarize the current run, or None when the mission has not run."""

    if run_started_at is None:
        return None
    run: list[AgentEvent] = []
    for event in events:
        if event.created_at < run_started_at:
            continue
        run.append(event)
        if event.event_type in _TERMINAL:
            break
    if not run:
        return None

    seconds = dict.fromkeys(STAGES, 0.0)
    rounds = dict.fromkeys(STAGES, 0)
    for previous, event in zip(run, run[1:]):
        stage = _stage_of(event)
        if stage not in seconds:
            continue
        seconds[stage] += (event.created_at - previous.created_at).total_seconds()
        if event.event_type == _ROUND_EVENTS.get(stage, event.event_type):
            rounds[stage] += 1

    return RunReport(
        outcome=_TERMINAL.get(run[-1].event_type, "unfinished"),
        total_seconds=(run[-1].created_at - run[0].created_at).total_seconds(),
        stages=[
            StageTiming(
                stage=stage, rounds=max(rounds[stage], 1), seconds=seconds[stage]
            )
            for stage in STAGES
            if rounds[stage] or seconds[stage]
        ],
        anomalies=[
            RunAnomaly(
                severity=_ANOMALIES[event.event_type],
                event_type=event.event_type,
                stage=_stage_of(event),
                message=event.message,
                occurred_at=event.created_at,
            )
            for event in run
            if event.event_type in _ANOMALIES
        ],
    )


def _stage_of(event: AgentEvent) -> str:
    """A failure is reported by the orchestrator on behalf of a stage."""

    if event.event_type == "workflow_failed":
        return str(event.metadata.get("failed_stage", event.agent_name))
    return event.agent_name
