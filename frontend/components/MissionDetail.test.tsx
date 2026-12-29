import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { MissionDetail } from "./MissionDetail";
import { stubApi } from "@/tests/stub-api";
import { workspace, completedWorkspace, taskBoard } from "@/tests/workspace-fixture";

afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers(); });

test("starts a mission asynchronously and refreshes its outcome", async () => {
  const fetchMock = vi.fn()
    .mockResolvedValueOnce(Response.json(workspace))
    .mockResolvedValueOnce(Response.json({ status: "accepted" }, { status: 202 }))
    .mockResolvedValueOnce(Response.json(completedWorkspace));
  stubApi(fetchMock, { board: taskBoard });
  render(<MissionDetail missionId="mission-1" />);
  await userEvent.click(await screen.findByRole("button", { name: "開始研究" }));
  expect(await screen.findByText("Test rationale")).toBeTruthy();
  expect(screen.getByText("Test success criterion")).toBeTruthy();
  await userEvent.click(screen.getByRole("tab", { name: /證據/ }));
  await userEvent.click(screen.getByText("Synthetic source", { selector: "summary *" }));
  expect(screen.getByRole("link", { name: "開啟原文" }).getAttribute("href")).toBe("https://example.com/test");
  expect(fetchMock.mock.calls[1][0]).toContain("/missions/mission-1/run/async");
  expect(fetchMock.mock.calls[1][1].method).toBe("POST");
});

test("a failed run request requires a status refresh before another attempt", async () => {
  stubApi(vi.fn().mockResolvedValueOnce(Response.json(workspace))
    .mockRejectedValueOnce(new Error("offline")));
  render(<MissionDetail missionId="mission-1" />);
  await userEvent.click(await screen.findByRole("button", { name: "開始研究" }));
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect((screen.getByRole("button", { name: "開始研究" }) as HTMLButtonElement).disabled).toBe(true);
  expect(screen.getByRole("button", { name: "重新整理狀態" })).toBeTruthy();
});

test("reports unavailable data and permits retry", async () => {
  stubApi(vi.fn().mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValueOnce(Response.json(workspace)));
  render(<MissionDetail missionId="mission-1" />);
  await userEvent.click(await screen.findByRole("button", { name: "重新整理狀態" }));
  expect(await screen.findByRole("heading", { name: "Test mission" })).toBeTruthy();
});

test("polls while running and stops after completion", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const fetchMock = vi.fn()
    .mockResolvedValueOnce(Response.json({ ...workspace, mission: { ...workspace.mission, status: "running" } }))
    .mockResolvedValueOnce(Response.json({ ...workspace, mission: { ...workspace.mission, status: "running" } }))
    .mockResolvedValueOnce(Response.json(completedWorkspace));
  stubApi(fetchMock, { board: taskBoard });
  render(<MissionDetail missionId="mission-1" />);
  await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
  await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
  expect(fetchMock).toHaveBeenCalledTimes(2);
  await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
  expect(fetchMock).toHaveBeenCalledTimes(3);
  expect(await screen.findByText("Test rationale")).toBeTruthy();
  const calls = fetchMock.mock.calls.length;
  await act(async () => { await vi.advanceTimersByTimeAsync(12_000); });
  expect(fetchMock).toHaveBeenCalledTimes(calls);
});

test("stops polling after a refresh failure", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const fetchMock = vi.fn()
    .mockResolvedValueOnce(Response.json({ ...workspace, mission: { ...workspace.mission, status: "running" } }))
    .mockRejectedValueOnce(new Error("offline"));
  stubApi(fetchMock, { board: taskBoard });
  render(<MissionDetail missionId="mission-1" />);
  await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
  await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
  expect(await screen.findByRole("alert")).toBeTruthy();
  await act(async () => { await vi.advanceTimersByTimeAsync(12_000); });
  expect(fetchMock).toHaveBeenCalledTimes(2);
});

test("cancels an in-flight request on unmount", async () => {
  const fetchMock = vi.fn().mockReturnValue(new Promise(() => {}));
  stubApi(fetchMock, { board: taskBoard });
  const view = render(<MissionDetail missionId="mission-1" />);
  await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
  const signal = fetchMock.mock.calls[0][1].signal;
  view.unmount();
  expect(signal.aborted).toBe(true);
});
