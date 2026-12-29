import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { TaskBoard } from "./TaskBoard";
import { completedWorkspace, halfDoneBoard, taskBoard } from "@/tests/workspace-fixture";

afterEach(() => { vi.unstubAllGlobals(); });

function renderBoard(onChanged?: () => void) {
  render(<TaskBoard missionId="mission-1" evidence={completedWorkspace.evidence}
    sources={completedWorkspace.sources} onChanged={onChanged} />);
}
const checkbox = (name: RegExp) => screen.findByRole("checkbox", { name }) as Promise<HTMLInputElement>;

test("locks a task behind its prerequisite and says which one", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(taskBoard)));
  renderBoard();

  expect((await checkbox(/準備測試資料/)).disabled).toBe(false);
  expect((await checkbox(/執行實驗/)).disabled).toBe(true);
  const blocked = screen.getByText(/須先完成/);
  expect(within(blocked).getByRole("link", { name: "準備測試資料" }).getAttribute("href")).toBe("#task-task-1");
});

test("saves a finished task and shows the progress the server returns", async () => {
  const fetchMock = vi.fn().mockResolvedValueOnce(Response.json(taskBoard))
    .mockResolvedValueOnce(Response.json(halfDoneBoard));
  vi.stubGlobal("fetch", fetchMock);
  const onChanged = vi.fn();
  renderBoard(onChanged);

  await userEvent.click(await checkbox(/準備測試資料/));

  expect((await screen.findByRole("progressbar")).getAttribute("aria-valuenow")).toBe("50");
  expect((await checkbox(/執行實驗/)).disabled).toBe(false);
  expect(fetchMock.mock.calls[1][0]).toContain("/missions/mission-1/tasks/task-1");
  expect(fetchMock.mock.calls[1][1]).toMatchObject({ method: "PATCH", body: '{"completed":true}' });
  expect(onChanged).toHaveBeenCalledTimes(1);
});

test("keeps the saved state and explains a refused change", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(Response.json(halfDoneBoard))
    .mockResolvedValueOnce(Response.json(
      { detail: { code: "dependent_tasks_completed", message: "english" } }, { status: 409 })));
  renderBoard();

  await userEvent.click(await checkbox(/準備測試資料/));

  expect((await screen.findByRole("alert")).textContent).toContain("請先取消後續任務");
  expect((await checkbox(/準備測試資料/)).checked).toBe(true);
});

test("links each task to the evidence behind it", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(taskBoard)));
  renderBoard();

  const [link] = await screen.findAllByRole("link", { name: "Synthetic source" });
  expect(link.getAttribute("href")).toBe("#evidence-evidence-1");
});
