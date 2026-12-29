"use client";

import { useEffect, useState } from "react";
import { getTaskBoard, setTaskCompleted } from "@/lib/api";
import { label, priorityLabels } from "@/lib/labels";
import type { BoardTask, EvidenceCard, SourceDocument, TaskBoardData, TaskReference } from "@/types/workspace";
import styles from "./workspace.module.css";

const stateLabels: Record<BoardTask["state"], string> = {
  done: "已完成", ready: "可以開始", locked: "等待前置任務",
};

function TaskLinks({ tasks }: { tasks: TaskReference[] }) {
  return tasks.map((task) => <a className={styles.link} key={task.id} href={`#task-${task.id}`}>{task.title}</a>);
}

/** The server decides what is allowed; this only shows its answer. */
export function TaskBoard({ missionId, evidence, sources, onChanged }: {
  missionId: string; evidence: EvidenceCard[]; sources: SourceDocument[]; onChanged?: () => void;
}) {
  const [board, setBoard] = useState<TaskBoardData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refusal, setRefusal] = useState<{ taskId: string; message: string } | null>(null);
  const [savingId, setSavingId] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    getTaskBoard(missionId, controller.signal).then(
      (data) => { setBoard(data); setError(null); },
      (cause) => { if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : "無法載入任務。"); },
    );
    return () => controller.abort();
  }, [missionId, attempt]);

  async function toggle(task: BoardTask) {
    setSavingId(task.id);
    setRefusal(null);
    try {
      setBoard(await setTaskCompleted(missionId, task.id, task.state !== "done"));
      onChanged?.();
    } catch (cause) {
      setRefusal({ taskId: task.id, message: cause instanceof Error ? cause.message : "無法儲存進度。" });
    } finally {
      setSavingId(null);
    }
  }

  const sourceTitles = new Map(sources.map((source) => [source.id, source.title]));
  const evidenceTitles = new Map(evidence.map((card) => [card.id, sourceTitles.get(card.source_id)]));

  return (
    <div>
      {error && <div className="alert" role="alert"><p>{error}</p>
        <button type="button" className="btn" onClick={() => setAttempt((value) => value + 1)}>重新載入任務</button></div>}
      {!board && !error && <p className={styles.muted} role="status">載入中…</p>}
      {board && <>
        <div className={styles.progress}>
          <strong>{board.progress_percent}%</strong>
          <div className={styles.progressTrack} role="progressbar" aria-label="研究進度"
            aria-valuemin={0} aria-valuemax={100} aria-valuenow={board.progress_percent}>
            <span style={{ width: `${board.progress_percent}%` }} />
          </div>
          <span className={styles.muted}>{board.done_count} / {board.total_count} 完成・剩 {board.remaining_hours} 小時</span>
        </div>
        <ol className={styles.rows}>{board.tasks.map((task) => (
          <li className={styles.task} key={task.id} id={`task-${task.id}`} data-state={task.state}>
            <input type="checkbox" aria-label={`${task.title}（${stateLabels[task.state]}）`} checked={task.state === "done"}
              disabled={task.state === "locked" || savingId !== null} onChange={() => toggle(task)} />
            <div>
              <details>
                <summary className={styles.row}>
                  <span className={styles.rowTitle}>{task.title}</span>
                  {task.priority === "high" && <span className={styles.high}>優先</span>}
                  <span className={styles.muted}>{task.estimated_hours} 小時</span>
                </summary>
                <div className={styles.body}>
                  <p className={styles.description}>{task.description}</p>
                  <dl className={styles.fields}>
                    <div><dt>優先順序</dt><dd>{label(priorityLabels, task.priority)}</dd></div>
                    {task.dependencies.length > 0 && <div><dt>前置任務</dt><dd><TaskLinks tasks={task.dependencies} /></dd></div>}
                    <div><dt>{task.addresses_kind === "question" ? "要回答的問題" : "要驗證的主張"}</dt>
                      <dd>{task.addresses_text ?? `未記錄（${task.addresses}）`}</dd></div>
                    <div><dt>{task.evidence_scope === "direction" ? "方向的證據" : "主張的證據"}</dt>
                      <dd>{task.evidence_ids.length ? task.evidence_ids.map((id) => (
                        <a className={styles.link} key={id} href={`#evidence-${id}`}>{evidenceTitles.get(id) ?? id}</a>
                      )) : "沒有引用證據"}</dd></div>
                  </dl>
                </div>
              </details>
              {task.blocked_by.length > 0 && <p className={styles.blocked}>須先完成：<TaskLinks tasks={task.blocked_by} /></p>}
              {refusal?.taskId === task.id && <p className={styles.taskError} role="alert">{refusal.message}</p>}
            </div>
          </li>
        ))}</ol>
      </>}
    </div>
  );
}
