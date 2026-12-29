import { vi } from "vitest";
import type { DemoStatus, TaskBoardData } from "@/types/workspace";

export const liveMode: DemoStatus = {
  demo_mode: false, mock_llm: false, frozen_sources: false,
  sample: { title: "範例題目", goal: "範例目標" },
};

/**
 * Answers the mode and task-board lookups every page makes by itself, so a
 * test can script the remaining requests in order.
 */
export function stubApi(
  mission: typeof fetch,
  { demo = liveMode, board }: { demo?: DemoStatus; board?: TaskBoardData } = {},
) {
  vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith("/demo")) return Promise.resolve(Response.json(demo));
    if (url.endsWith("/tasks") && board) return Promise.resolve(Response.json(board));
    return mission(input, init);
  });
}
