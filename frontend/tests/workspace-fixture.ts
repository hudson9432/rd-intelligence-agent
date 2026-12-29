import type { BoardTask, MissionWorkspaceData, TaskBoardData } from "@/types/workspace";

// Synthetic UI fixture; never presented as a real research source.
export const workspace: MissionWorkspaceData = {
  mission: { id: "mission-1", title: "Test mission", goal: "Evaluate a test hypothesis",
    status: "created", created_at: "2026-09-05T00:00:00Z", updated_at: "2026-09-05T00:00:00Z" },
  sources: [], evidence: [], opportunities: [], events: [], run_started_at: null,
  summary: null, action_plan: null, error: null,
};

export const completedWorkspace: MissionWorkspaceData = {
  ...workspace, mission: { ...workspace.mission, status: "completed" },
  sources: [{ id: "source-1", mission_id: "mission-1", title: "Synthetic source", url: "https://example.com/test",
    source_type: "arxiv", published_at: null, authors_json: [], raw_summary: null,
    content: "Synthetic excerpt", content_hash: "a".repeat(64), created_at: "2026-09-05T00:00:00Z" }],
  evidence: [{ id: "evidence-1", mission_id: "mission-1", source_id: "source-1", problem: "Test problem",
    method: "Test method", benchmark: null, result: null, limitation: "Test limitation",
    technology_tags_json: [], evidence_snippets_json: ["Synthetic excerpt"], relevance_score: 0.8,
    extraction_confidence: 0.7, created_at: "2026-09-05T00:00:00Z" }],
  summary: { iterations_used: 0, evidence_count: 1, query_history: ["test query"],
    handoff_status: "ready_for_poc", poc_candidates: [],
    decision: { recommendation: "proceed_with_poc", rationale: "Test rationale", selected_direction_id: "direction-1" } },
  action_plan: { id: "plan-1", mission_id: "mission-1", title: "Synthetic PoC", summary: "Test plan",
    estimated_effort: "2 hours", success_metrics_json: ["Test success criterion"], created_at: "2026-09-05T00:00:00Z",
    tasks_json: [{ id: "task-1", title: "Test task", description: "Check the hypothesis", priority: "high",
      addresses: "claim-1", estimated_hours: 2, status: "pending", dependencies: [] }] },
};

const firstTask: BoardTask = {
  id: "task-1", title: "準備測試資料", description: "Check the hypothesis", priority: "high", estimated_hours: 2,
  dependencies: [], state: "ready", blocked_by: [], completed_at: null, addresses: "claim-1",
  addresses_kind: "claim", addresses_text: "Test claim", evidence_ids: ["evidence-1"], evidence_scope: "claim",
};
const secondTask: BoardTask = {
  ...firstTask, id: "task-2", title: "執行實驗", state: "locked",
  dependencies: [{ id: "task-1", title: "準備測試資料" }], blocked_by: [{ id: "task-1", title: "準備測試資料" }],
};

export const taskBoard: TaskBoardData = {
  mission_id: "mission-1", plan_id: "plan-1", plan_title: "Synthetic PoC", progress_percent: 0,
  total_count: 2, done_count: 0, ready_count: 1, locked_count: 1, total_hours: 4, remaining_hours: 4,
  tasks: [firstTask, secondTask],
};

export const halfDoneBoard: TaskBoardData = {
  ...taskBoard, progress_percent: 50, done_count: 1, locked_count: 0, remaining_hours: 2,
  tasks: [{ ...firstTask, state: "done", completed_at: "2026-12-28T00:00:00Z" },
    { ...secondTask, state: "ready", blocked_by: [] }],
};
