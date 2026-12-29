import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { MissionResults } from "./MissionResults";
import { stubApi } from "@/tests/stub-api";
import { workspace, completedWorkspace, taskBoard } from "@/tests/workspace-fixture";
import type { AgentEvent, MissionWorkspaceData } from "@/types/workspace";

function event(id: string, message: string): AgentEvent {
  return { id, mission_id: "mission-1", agent_name: "search", event_type: "queries_generated",
    message, metadata: {}, created_at: "2026-09-05T00:00:00Z" };
}

function running(events: AgentEvent[]): MissionWorkspaceData {
  return { ...workspace, mission: { ...workspace.mission, status: "running" },
    run_started_at: "2026-09-05T00:00:00Z", events };
}

let scrollIntoView: ReturnType<typeof vi.fn>;

beforeEach(() => {
  stubApi(vi.fn(), { board: taskBoard });
  scrollIntoView = vi.fn();
  Element.prototype.scrollIntoView = scrollIntoView as unknown as Element["scrollIntoView"];
});
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

test("follows the newest entry while a run is in progress", () => {
  const { rerender } = render(<MissionResults workspace={running([event("event-1", "First step")])} />);
  scrollIntoView.mockClear();

  rerender(<MissionResults workspace={running([event("event-1", "First step"), event("event-2", "Second step")])} />);

  expect(scrollIntoView).toHaveBeenCalled();
  expect(screen.getByText("Second step")).toBeTruthy();
});

test("waits for the first event before moving the page", () => {
  const { rerender } = render(<MissionResults workspace={workspace} />);
  scrollIntoView.mockClear();

  // The run has started but produced nothing yet: there is nothing to move to.
  rerender(<MissionResults workspace={running([])} />);

  expect(scrollIntoView).not.toHaveBeenCalled();
});

test("shows work in progress only while the run is live", () => {
  const { container, rerender } = render(<MissionResults workspace={running([event("event-1", "First step")])} />);
  expect(container.querySelector("[aria-hidden='true']")).toBeTruthy();

  rerender(<MissionResults workspace={completedWorkspace} />);

  expect(container.querySelector("[aria-hidden='true']")).toBeNull();
});

test("leaves the page alone once the run is over", () => {
  const { rerender } = render(<MissionResults workspace={completedWorkspace} />);
  scrollIntoView.mockClear();

  rerender(<MissionResults workspace={{ ...completedWorkspace, events: [event("event-1", "Finished step")] }} />);

  expect(scrollIntoView).not.toHaveBeenCalled();
});

test("returns to the outcome when a followed run finishes", () => {
  const { rerender } = render(<MissionResults workspace={running([event("event-1", "First step")])} />);
  scrollIntoView.mockClear();

  rerender(<MissionResults workspace={completedWorkspace} />);

  expect(scrollIntoView.mock.contexts[0]).toBe(screen.getByRole("region", { name: "研究狀態" }));
});

test("renders without programmatic scrolling available", () => {
  // Not every environment implements scrollIntoView; losing it must cost the
  // follow behaviour only, never the results themselves.
  Element.prototype.scrollIntoView = undefined as unknown as Element["scrollIntoView"];

  render(<MissionResults workspace={running([event("event-1", "First step")])} />);

  expect(screen.getByText("First step")).toBeTruthy();
});

test("offers exports only for a finished run", () => {
  const { rerender } = render(<MissionResults workspace={completedWorkspace} />);
  expect(screen.getByRole("link", { name: "匯出任務" }).getAttribute("href"))
    .toContain("/missions/mission-1/export/tasks.csv");

  rerender(<MissionResults workspace={workspace} />);

  expect(screen.queryByRole("link", { name: /匯出/ })).toBeNull();
});

test("describes events in Chinese and keeps the original message", () => {
  const known = { ...event("event-1", "Generated 4 new search query/queries."), metadata: { query_count: 4 } };
  const unknown = { ...event("event-2", "Something new happened."), event_type: "not_mapped_yet" };
  render(<MissionResults workspace={{ ...completedWorkspace, events: [known, unknown] }} />);

  expect(screen.getByText("產生 4 組搜尋查詢")).toBeTruthy();
  expect(screen.getByText(/Generated 4 new search/)).toBeTruthy();
  expect(screen.getByText("Something new happened.")).toBeTruthy();
});

test("opens on the tasks and shows one tab at a time", async () => {
  render(<MissionResults workspace={completedWorkspace} />);
  expect(screen.getByRole("tab", { name: /任務/ }).getAttribute("aria-selected")).toBe("true");

  await userEvent.click(screen.getByRole("tab", { name: /結論/ }));

  expect(screen.getByText("Test rationale").closest("[hidden]")).toBeNull();
  expect(screen.queryByRole("progressbar")).toBeNull();
});

test("opens the evidence behind a task in its own tab", async () => {
  render(<MissionResults workspace={completedWorkspace} />);

  await userEvent.click(await screen.findByText("準備測試資料", { selector: "summary *" }));
  await userEvent.click(screen.getAllByRole("link", { name: "Synthetic source" })[0]);

  expect(screen.getByRole("tab", { name: /證據/ }).getAttribute("aria-selected")).toBe("true");
  expect((document.getElementById("evidence-evidence-1") as HTMLDetailsElement).open).toBe(true);
});

test("names the fields a source did not provide", () => {
  render(<MissionResults workspace={completedWorkspace} />);
  expect(screen.getByText("評測基準、結果")).toBeTruthy();
});

test("leaves a reader on the tab they opened when the run finishes", async () => {
  const live = running([event("event-1", "First step")]);
  const { rerender } = render(<MissionResults workspace={live} />);
  await userEvent.click(screen.getByRole("tab", { name: /證據/ }));
  scrollIntoView.mockClear();

  rerender(<MissionResults workspace={{ ...completedWorkspace, run_started_at: live.run_started_at }} />);

  expect(screen.getByRole("tab", { name: /證據/ }).getAttribute("aria-selected")).toBe("true");
  expect(scrollIntoView).not.toHaveBeenCalled();
});
