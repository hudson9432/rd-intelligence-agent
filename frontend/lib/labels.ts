import type { AgentEvent } from "@/types/workspace";

type Labels = Record<string, string>;

export const missionStatusLabels: Labels = {
  created: "尚未開始", running: "執行中", completed: "已完成", failed: "執行失敗",
};
export const sourceLabels: Labels = { arxiv: "arXiv", github: "GitHub" };
export const agentLabels: Labels = {
  orchestrator: "流程控制", search: "搜尋資料", evidence: "整理證據", analysis: "分析方向",
  decision: "可行性判斷", action: "實驗規劃", user: "使用者",
};
export const priorityLabels: Labels = { high: "高", medium: "中", low: "低" };
export const verdictLabels: Labels = {
  supported: "證據支持", contested: "正反證據並存", unknown: "證據尚不足以判斷", refuted: "證據反對",
};
export const effortLabels: Labels = {
  "about 1 day": "約 1 天", "about 3 days": "約 3 天", "about 1 week": "約 1 週",
  "about 2 weeks": "約 2 週", "more than 2 weeks": "超過 2 週",
};
const handoffLabels: Labels = {
  ready_for_poc: "找到可進行實驗的方向", research_required: "證據不足，需要補充搜尋",
  no_viable_direction: "沒有可行的方向",
};
const recommendationLabels: Labels = {
  proceed_with_poc: "建議進行小規模實驗", do_not_proceed: "不建議進行",
};

/** Falls back to the raw value, so an unmapped state is visible rather than hidden. */
export function label(labels: Labels, value: string): string {
  return labels[value] ?? value;
}

/** Chinese summary of an event, or null when its own message says it better. */
export function describeEvent(event: AgentEvent): string | null {
  let complete = true;
  const summary = summarize(event.event_type, (key) => {
    const value = event.metadata[key];
    if (value === undefined || value === null) complete = false;
    return String(value);
  });
  return complete ? summary : null;
}

function summarize(eventType: string, text: (key: string) => string): string | null {
  switch (eventType) {
    case "workflow_started": return "開始執行研究流程";
    case "queries_generated": return `產生 ${text("query_count")} 組搜尋查詢`;
    case "sources_retrieved": return `取得 ${text("source_count")} 份資料`;
    case "source_unavailable": return "部分資料來源無法連線，本輪以其餘來源繼續";
    case "evidence_extracted": return `整理出 ${text("extracted_count")} 張證據卡，累計 ${text("total_count")} 張`;
    case "handoff_produced": return `分析結果：${label(handoffLabels, text("handoff_status"))}`;
    case "targeted_research_started": return `進行第 ${text("iteration")} 輪補充搜尋`;
    case "research_budget_exhausted": return `已達補充搜尋上限 ${text("max_iterations")} 輪，以現有證據作結`;
    case "decision_made": return `判斷結果：${label(recommendationLabels, text("recommendation"))}`;
    case "action_plan_created": return `產生實驗計畫，共 ${text("task_count")} 項任務`;
    case "action_plan_skipped": return "選定的方向沒有產生實驗計畫";
    case "workflow_completed": return "研究流程執行完畢";
    case "workflow_failed": return `研究流程中止，發生於「${label(agentLabels, text("failed_stage"))}」階段`;
    case "task_completed": return `完成任務「${text("task_title")}」，進度 ${text("progress_percent")}%`;
    case "task_reopened": return `取消完成任務「${text("task_title")}」，進度 ${text("progress_percent")}%`;
    default: return null;
  }
}
