import type { DemoStatus, MissionWorkspaceData, TaskBoardData } from "@/types/workspace";

export const apiBaseUrl = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(message: string, public readonly status = 0) { super(message); }
}

const messagesByCode: Record<string, string> = {
  mission_not_found: "找不到這個研究任務。",
  workflow_already_running: "這個研究任務正在執行中。",
  action_plan_not_available: "目前的執行結果沒有實驗計畫。",
  task_not_found: "找不到這項任務，計畫可能已經更新。",
  task_locked: "前置任務尚未完成，無法完成這項任務。",
  dependent_tasks_completed: "後續任務已經完成，請先取消後續任務。",
  invalid_task_graph: "計畫的前置關係有誤，無法追蹤進度。",
  demo_mode_disabled: "目前不是離線展示模式，無法執行範例研究。",
};

/** Bounds reads as well as headers; caller cancellation always wins. */
export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const controller = new AbortController();
  const abort = () => controller.abort();
  let timedOut = false;
  const timer = setTimeout(() => { timedOut = true; controller.abort(); }, 10_000);
  init.signal?.addEventListener("abort", abort, { once: true });
  if (init.signal?.aborted) abort();
  try {
    const response = await fetch(`${apiBaseUrl}${path}`, {
      ...init, cache: "no-store", signal: controller.signal,
    });
    const payload: unknown = await response.json().catch(() => null);
    if (!response.ok) {
      const detail = payload && typeof payload === "object" && "detail" in payload ? payload.detail : null;
      const code = detail && typeof detail === "object" && "code" in detail ? String(detail.code) : "";
      const message = messagesByCode[code] ?? (typeof detail === "string" ? detail
        : detail && typeof detail === "object" && "message" in detail && typeof detail.message === "string"
          ? detail.message : `請求失敗（HTTP ${response.status}）。`);
      throw new ApiError(message, response.status);
    }
    if (payload === null) throw new ApiError("後端回傳的資料格式不正確。");
    return payload as T;
  } catch (error) {
    if (init.signal?.aborted) throw new DOMException("Aborted", "AbortError");
    if (timedOut) throw new ApiError("請求逾時，請先重新整理狀態再試。");
    if (error instanceof ApiError) throw error;
    throw new ApiError("無法連線到後端，請確認後端已啟動後再重新整理。");
  } finally {
    clearTimeout(timer);
    init.signal?.removeEventListener("abort", abort);
  }
}

export async function getWorkspace(missionId: string, signal: AbortSignal): Promise<MissionWorkspaceData> {
  const data = await apiRequest<MissionWorkspaceData>(`/missions/${encodeURIComponent(missionId)}/workspace`, { signal });
  if (!data || !data.mission || data.mission.id !== missionId ||
      !["created", "running", "completed", "failed"].includes(data.mission.status) ||
      ![data.sources, data.evidence, data.opportunities, data.events].every(Array.isArray)) {
    throw new ApiError("後端回傳的任務資料格式不正確。");
  }
  return data;
}

export function getTaskBoard(missionId: string, signal: AbortSignal): Promise<TaskBoardData> {
  return apiRequest<TaskBoardData>(`/missions/${encodeURIComponent(missionId)}/tasks`, { signal });
}

export function setTaskCompleted(missionId: string, taskId: string, completed: boolean): Promise<TaskBoardData> {
  return apiRequest<TaskBoardData>(`/missions/${encodeURIComponent(missionId)}/tasks/${encodeURIComponent(taskId)}`, {
    method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ completed }),
  });
}

export function getDemoStatus(signal: AbortSignal): Promise<DemoStatus> {
  return apiRequest<DemoStatus>("/demo", { signal });
}

export function exportUrl(missionId: string, file: "report.md" | "tasks.csv"): string {
  return `${apiBaseUrl}/missions/${encodeURIComponent(missionId)}/export/${file}`;
}
