import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, test, vi } from "vitest";
import Home from "./page";
import { liveMode, stubApi } from "@/tests/stub-api";
import { routerPush } from "@/tests/setup";
import type { ResearchMission } from "@/types/mission";

const createdMission: ResearchMission = {
  id: "9cfcf6e8-7bc7-4684-8ba4-55706c8bd98a",
  title: "Evaluate multimodal RAG",
  goal: "Compare retrieval quality and implementation cost.",
  status: "created",
  created_at: "2026-09-04T06:00:00Z",
  updated_at: "2026-09-04T06:00:00Z",
};

const runningMission: ResearchMission = {
  ...createdMission,
  id: "53e0928d-05ed-477c-98a0-9eab3ee2c7a7",
  status: "running",
};

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("mission workspace", () => {
  test("closes and clears the form after the API creates a mission", async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse([]))
      .mockResolvedValueOnce(jsonResponse(createdMission, 201));
    stubApi(fetchMock);
    const user = userEvent.setup();

    render(<Home />);
    await screen.findByText("還沒有研究任務");

    await user.click(screen.getByRole("button", { name: /建立研究任務/ }));
    await user.type(screen.getByLabelText("任務名稱"), createdMission.title);
    await user.type(screen.getByLabelText("研究目標"), createdMission.goal);
    await user.click(screen.getByRole("button", { name: "建立任務" }));

    expect(await screen.findByRole("heading", { name: createdMission.title })).toBeTruthy();
    expect(screen.queryByText("還沒有研究任務")).toBeNull();
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "建立任務" })).toBeNull();
    });
    expect(screen.queryByText(/無法建立研究任務/)).toBeNull();
  });

  test("keeps the form open and reports an API creation failure", async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse([]))
      .mockResolvedValueOnce(jsonResponse({ detail: "Internal error" }, 500));
    stubApi(fetchMock);
    const user = userEvent.setup();

    render(<Home />);
    await screen.findByText("還沒有研究任務");

    await user.click(screen.getByRole("button", { name: /建立研究任務/ }));
    await user.type(screen.getByLabelText("任務名稱"), createdMission.title);
    await user.type(screen.getByLabelText("研究目標"), createdMission.goal);
    await user.click(screen.getByRole("button", { name: "建立任務" }));

    expect(await screen.findByText(/無法建立研究任務/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "建立任務" })).toBeTruthy();
    expect((screen.getByLabelText("任務名稱") as HTMLInputElement).value).toBe(
      createdMission.title,
    );
    expect((screen.getByLabelText("研究目標") as HTMLTextAreaElement).value).toBe(
      createdMission.goal,
    );
  });

  test("lists each mission with its status and a link to it", async () => {
    stubApi(vi.fn<typeof fetch>().mockResolvedValue(jsonResponse([runningMission])));

    render(<Home />);
    const link = await screen.findByRole("link", { name: runningMission.title });

    expect(link.getAttribute("href")).toBe(`/missions/${runningMission.id}`);
    expect(within(link.closest("article")!).getByText("執行中")).toBeTruthy();
  });

  test("updates a running mission without a manual refresh", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    stubApi(vi.fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse([runningMission]))
      .mockResolvedValueOnce(jsonResponse([{ ...runningMission, status: "completed" }])));

    render(<Home />);
    await screen.findByText("執行中");
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });

    expect(await screen.findByText("已完成")).toBeTruthy();
  });

  test("keeps a newly created mission when the initial request finishes later", async () => {
    let resolveInitialRequest: ((response: Response) => void) | undefined;
    const initialRequest = new Promise<Response>((resolve) => {
      resolveInitialRequest = resolve;
    });
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockReturnValueOnce(initialRequest)
      .mockResolvedValueOnce(jsonResponse(createdMission, 201));
    stubApi(fetchMock);
    const user = userEvent.setup();

    render(<Home />);
    await user.click(screen.getByRole("button", { name: /建立研究任務/ }));
    await user.type(screen.getByLabelText("任務名稱"), createdMission.title);
    await user.type(screen.getByLabelText("研究目標"), createdMission.goal);
    await user.click(screen.getByRole("button", { name: "建立任務" }));
    expect(await screen.findByRole("heading", { name: createdMission.title })).toBeTruthy();

    resolveInitialRequest?.(jsonResponse([]));

    await waitFor(() => {
      expect(screen.queryByText("載入中…")).toBeNull();
      expect(screen.getByRole("heading", { name: createdMission.title })).toBeTruthy();
    });
  });

  test("does not show a stale loading error after a mission is created", async () => {
    let rejectInitialRequest: ((reason: Error) => void) | undefined;
    const initialRequest = new Promise<Response>((_, reject) => {
      rejectInitialRequest = reject;
    });
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockReturnValueOnce(initialRequest)
      .mockResolvedValueOnce(jsonResponse(createdMission, 201));
    stubApi(fetchMock);
    const user = userEvent.setup();

    render(<Home />);
    await user.click(screen.getByRole("button", { name: /建立研究任務/ }));
    await user.type(screen.getByLabelText("任務名稱"), createdMission.title);
    await user.type(screen.getByLabelText("研究目標"), createdMission.goal);
    await user.click(screen.getByRole("button", { name: "建立任務" }));
    expect(await screen.findByRole("heading", { name: createdMission.title })).toBeTruthy();

    rejectInitialRequest?.(new Error("Connection failed"));

    await waitFor(() => {
      expect(screen.queryByText("載入中…")).toBeNull();
    });
    expect(screen.queryByText(/無法連線到後端/)).toBeNull();
  });

  test("stops loading and reports when the API request times out", async () => {
    vi.useFakeTimers();
    stubApi(
      vi.fn<typeof fetch>().mockImplementation((_input, init) => {
        return new Promise<Response>((_, reject) => {
          init?.signal?.addEventListener(
            "abort",
            () => reject(new DOMException("Timed out", "AbortError")),
            { once: true },
          );
        });
      }),
    );

    render(<Home />);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000);
    });

    expect(screen.queryByText("載入中…")).toBeNull();
    expect(screen.getByText(/無法連線到後端/)).toBeTruthy();
  });

  test("hides the sample controls outside demo mode", async () => {
    stubApi(vi.fn<typeof fetch>().mockResolvedValue(jsonResponse([])));

    render(<Home />);
    await screen.findByText("還沒有研究任務");

    expect(screen.queryByRole("button", { name: "開始範例研究" })).toBeNull();
    expect(screen.queryByLabelText("執行模式")).toBeNull();
  });

  test("starts the offline sample, labels it, and opens the mission", async () => {
    const fetchMock = vi.fn<typeof fetch>().mockImplementation(async (_input, init) =>
      init?.method === "POST" ? jsonResponse({ mission_id: "sample-1" }, 202) : jsonResponse([]));
    stubApi(fetchMock, { demo: { ...liveMode, demo_mode: true, mock_llm: true, frozen_sources: true } });

    render(<Home />);
    expect(await screen.findByText(/離線展示/)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "開始範例研究" }));

    await waitFor(() => expect(routerPush).toHaveBeenCalledWith("/missions/sample-1"));
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/demo/missions"))).toBe(true);
  });

  test("fills the form with the sample question in demo mode", async () => {
    stubApi(vi.fn<typeof fetch>().mockResolvedValue(jsonResponse([])),
      { demo: { ...liveMode, demo_mode: true, mock_llm: true, frozen_sources: true } });

    render(<Home />);
    await screen.findByText(/離線展示/);
    await userEvent.click(screen.getByRole("button", { name: /建立研究任務/ }));
    await userEvent.click(screen.getByRole("button", { name: "填入範例題目" }));

    expect((screen.getByLabelText("任務名稱") as HTMLInputElement).value).toBe("範例題目");
    expect((screen.getByLabelText("研究目標") as HTMLTextAreaElement).value).toBe("範例目標");
  });
});
