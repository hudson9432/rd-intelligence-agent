"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ApiError, apiRequest, getWorkspace } from "@/lib/api";
import type { MissionWorkspaceData } from "@/types/workspace";
import { MissionResults } from "./MissionResults";
import { TopBar } from "./TopBar";
import styles from "./workspace.module.css";

export function MissionDetail({ missionId }: { missionId: string }) {
  const [workspace, setWorkspace] = useState<MissionWorkspaceData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refresh, setRefresh] = useState(0);
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const runRequest = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      try {
        const data = await getWorkspace(missionId, controller.signal);
        if (controller.signal.aborted) return;
        setWorkspace(data);
        setError(null);
        if (data.mission.status === "running") timer = setTimeout(load, 3000);
      } catch (cause) {
        if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : "無法載入研究任務。");
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    void load();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [missionId, refresh]);

  useEffect(() => () => runRequest.current?.abort(), [missionId]);

  function refreshStatus() {
    setLoading(true);
    setRefresh((value) => value + 1);
  }

  // Ticking a task adds an activity entry; fetch it without a loading state.
  const reloadQuietly = useCallback(() => setRefresh((value) => value + 1), []);

  async function startResearch() {
    if (starting || loading || error || workspace?.mission.status === "running") return;
    setStarting(true);
    const controller = new AbortController();
    runRequest.current = controller;
    try {
      await apiRequest(`/missions/${encodeURIComponent(missionId)}/run/async`, { method: "POST", signal: controller.signal });
      if (!controller.signal.aborted) refreshStatus();
    } catch (cause) {
      if (controller.signal.aborted) return;
      if (cause instanceof ApiError && cause.status === 409) {
        refreshStatus();
      } else {
        // Never retry a side-effectful POST: it may have been accepted already.
        setError(`${cause instanceof Error ? cause.message : "無法開始研究。"}請按「重新整理狀態」確認研究是否已經開始。`);
      }
    } finally {
      if (!controller.signal.aborted) setStarting(false);
    }
  }

  const mission = workspace?.mission;
  const running = mission?.status === "running";
  return (
    <>
      <TopBar />
      <main className={`shell ${styles.page}`}>
        <Link href="/" className={styles.back}>← 研究任務</Link>
        <header className={styles.header}>
          <div>
            <h1>{mission?.title ?? "研究任務"}</h1>
            {mission && <p className={styles.goal}>{mission.goal}</p>}
          </div>
          {mission && <button className={mission.status === "created" ? "btn primary" : "btn"} onClick={startResearch}
            disabled={starting || loading || running || !!error}>
            {starting ? "啟動中…" : running ? "執行中…" : mission.status === "created" ? "開始研究" : "重新執行"}
          </button>}
        </header>
        {!workspace && loading && <p className={styles.muted} role="status">載入中…</p>}
        {error && <div className="alert" role="alert">
          <p>{error}</p>
          {workspace && <p>以下是上次成功取得的資料。</p>}
          <button className="btn" onClick={refreshStatus} disabled={loading || starting}>重新整理狀態</button>
        </div>}
        {workspace && <MissionResults workspace={workspace} onTaskChanged={reloadQuietly} />}
      </main>
    </>
  );
}
