"use client";

import {
  createContext,
  type FormEvent,
  type ReactNode,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import type { ResearchMission } from "@/types/mission";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { apiRequest, getDemoStatus } from "@/lib/api";
import { label, missionStatusLabels } from "@/lib/labels";
import type { WorkflowRunAccepted } from "@/types/mission";
import type { DemoStatus } from "@/types/workspace";
import styles from "../app/page.module.css";

type MissionContextValue = {
  missions: ResearchMission[];
  isLoading: boolean;
  isFormOpen: boolean;
  isSubmitting: boolean;
  error: string | null;
  unavailable: boolean;
  refreshMissions: () => void;
  toggleForm: () => void;
  createMission: (event: FormEvent<HTMLFormElement>) => Promise<void>;
};

const MissionContext = createContext<MissionContextValue | null>(null);

function useMissions() {
  const context = useContext(MissionContext);
  if (context === null) {
    throw new Error("Mission components must be rendered inside MissionProvider.");
  }
  return context;
}

function mergeMissions(
  currentMissions: ResearchMission[],
  loadedMissions: ResearchMission[],
) {
  const currentIds = new Set(currentMissions.map((mission) => mission.id));
  return [
    ...currentMissions,
    ...loadedMissions.filter((mission) => !currentIds.has(mission.id)),
  ];
}

export function MissionProvider({ children }: { children: ReactNode }) {
  const [missions, setMissions] = useState<ResearchMission[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [submissionError, setSubmissionError] = useState<string | null>(null);
  const hasCreatedMission = useRef(false);
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    async function loadMissions() {
      try {
        const loadedMissions = await apiRequest<ResearchMission[]>("/missions", {
          signal: controller.signal,
        });
        if (!Array.isArray(loadedMissions)) throw new Error("Invalid mission list.");
        if (controller.signal.aborted) return;
        setMissions((currentMissions) =>
          mergeMissions(loadedMissions, currentMissions),
        );
        setLoadError(null);
      } catch {
        if (!controller.signal.aborted && !hasCreatedMission.current) {
          setLoadError("無法連線到後端，請確認後端已啟動。");
        }
      } finally {
        if (!controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }

    void loadMissions();
    return () => controller.abort();
  }, [refresh]);

  // The list has no refresh button, so it keeps itself current while a run is live.
  useEffect(() => {
    if (loadError || !missions.some((mission) => mission.status === "running")) return;
    const timer = setTimeout(() => setRefresh((value) => value + 1), 5000);
    return () => clearTimeout(timer);
  }, [missions, loadError]);

  async function createMission(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setIsSubmitting(true);
    setSubmissionError(null);

    const formData = new FormData(form);
    const payload = {
      title: String(formData.get("title") ?? "").trim(),
      goal: String(formData.get("goal") ?? "").trim(),
    };

    try {
      const mission = await apiRequest<ResearchMission>("/missions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      hasCreatedMission.current = true;
      setLoadError(null);
      setMissions((currentMissions) =>
        mergeMissions([mission], currentMissions),
      );
      form.reset();
      setIsFormOpen(false);
    } catch {
      setSubmissionError(
        "無法建立研究任務，請確認後端已啟動。",
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <MissionContext.Provider
      value={{
        missions,
        isLoading,
        isFormOpen,
        isSubmitting,
        error: submissionError ?? loadError,
        unavailable: loadError !== null,
        refreshMissions: () => {
          hasCreatedMission.current = false;
          setIsLoading(true);
          setRefresh((value) => value + 1);
        },
        toggleForm: () => setIsFormOpen((isOpen) => !isOpen),
        createMission,
      }}
    >
      {children}
    </MissionContext.Provider>
  );
}

export function MissionControls() {
  const { createMission, error, isFormOpen, isLoading, isSubmitting, refreshMissions, toggleForm, unavailable } =
    useMissions();
  const router = useRouter();
  const formRef = useRef<HTMLFormElement>(null);
  const [demo, setDemo] = useState<DemoStatus | null>(null);
  const [isStartingSample, setIsStartingSample] = useState(false);
  const [sampleError, setSampleError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    // Without a status the sample controls simply stay hidden.
    getDemoStatus(controller.signal).then(setDemo, () => {});
    return () => controller.abort();
  }, []);

  async function startSample() {
    setIsStartingSample(true);
    setSampleError(null);
    try {
      const run = await apiRequest<WorkflowRunAccepted>("/demo/missions", { method: "POST" });
      router.push(`/missions/${run.mission_id}`);
    } catch (cause) {
      setSampleError(cause instanceof Error ? cause.message : "無法開始範例研究。");
      setIsStartingSample(false);
    }
  }

  function fillSample() {
    const form = formRef.current;
    if (!form || !demo) return;
    (form.elements.namedItem("title") as HTMLInputElement).value = demo.sample.title;
    (form.elements.namedItem("goal") as HTMLTextAreaElement).value = demo.sample.goal;
  }

  const message = sampleError ?? error;
  return (
    <>
      <header className={styles.header}>
        <h1>研究任務</h1>
        <div className={styles.actions}>
          <button className="btn" type="button" onClick={toggleForm} aria-expanded={isFormOpen}>
            {isFormOpen ? "取消" : "建立研究任務"}
          </button>
          {demo?.demo_mode && (
            <button className="btn primary" type="button" onClick={startSample} disabled={isStartingSample}>
              {isStartingSample ? "準備中…" : "開始範例研究"}
            </button>
          )}
        </div>
      </header>
      {isFormOpen && (
        <form className={styles.form} onSubmit={createMission} ref={formRef}>
          <label>
            任務名稱
            <input name="title" required maxLength={200} placeholder="RAG 問答系統可靠性評估" />
          </label>
          <label>
            研究目標
            <textarea name="goal" required placeholder="想回答什麼問題？" />
          </label>
          <div className={styles.formFooter}>
            <button className="btn primary" type="submit" disabled={isSubmitting}>
              {isSubmitting ? "建立中…" : "建立任務"}
            </button>
            {demo?.demo_mode && (
              <span>離線資料僅限 RAG 主題　<button type="button" onClick={fillSample}>填入範例題目</button></span>
            )}
          </div>
        </form>
      )}
      {message && (
        <div className="alert" role="alert">
          {message}{" "}
          {unavailable && <button type="button" className="btn" disabled={isLoading} onClick={refreshMissions}>重新整理</button>}
        </div>
      )}
    </>
  );
}

const shortDate = new Intl.DateTimeFormat("zh-TW", { timeZone: "Asia/Taipei", month: "numeric", day: "numeric" });

export function MissionList() {
  const { isLoading, missions, unavailable } = useMissions();

  if (missions.length === 0) {
    if (isLoading) return <p className={styles.loading} role="status">載入中…</p>;
    if (unavailable) return null;
    return (
      <div className={styles.empty}>
        <h2>還沒有研究任務</h2>
        <p>輸入研究問題，取得證據、結論與實驗任務。</p>
      </div>
    );
  }
  return (
    <div className={styles.list}>
      {missions.map((mission) => (
        <article className={styles.item} key={mission.id}>
          <div>
            <h2><Link href={`/missions/${mission.id}`}>{mission.title}</Link></h2>
            <p>{mission.goal}</p>
          </div>
          <span className="status" data-status={mission.status}>{label(missionStatusLabels, mission.status)}</span>
          <time dateTime={mission.created_at}>{shortDate.format(new Date(mission.created_at))}</time>
        </article>
      ))}
    </div>
  );
}
