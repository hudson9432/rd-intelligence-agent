"use client";

import { type KeyboardEvent, type MouseEvent, type ReactNode, useEffect, useRef, useState } from "react";
import { exportUrl } from "@/lib/api";
import { agentLabels, describeEvent, label, missionStatusLabels, sourceLabels, verdictLabels } from "@/lib/labels";
import type { MissionWorkspaceData, Opportunity, PocCandidate, SourceDocument } from "@/types/workspace";
import { TaskBoard } from "./TaskBoard";
import styles from "./workspace.module.css";

// Following the log is a convenience, never a requirement. Where the platform
// does not provide programmatic scrolling the page simply does not follow,
// rather than taking the whole results view down with it.
function follow(target: Element | null | undefined, block: ScrollLogicalPosition) {
  if (typeof target?.scrollIntoView !== "function") return;
  const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  target.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block });
}

function sourceUrl(value: string): string | undefined {
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) ? url.href : undefined;
  } catch { return undefined; }
}

type TabId = "plan" | "decision" | "evidence" | "activity";

const scoreFields = [
  ["新穎性", "novelty"], ["成熟度", "technical_maturity"], ["難度", "implementation_difficulty"],
  ["符合目標", "goal_alignment"], ["可行性", "poc_feasibility"], ["證據強度", "evidence_strength"],
] as const;

/** Numbered like citations; the numbers match the evidence tab. */
function EvidenceLinks({ ids, numbers }: { ids: string[]; numbers: Map<string, number> }) {
  if (!ids.length) return <>沒有引用證據</>;
  return ids.map((id) => (
    <a className={styles.citation} key={id} href={`#evidence-${id}`} title={`證據 ${id}`}>
      {numbers.has(id) ? `證據 ${numbers.get(id)}` : `證據 ${id.slice(0, 8)}`}
    </a>
  ));
}

function Scores({ item }: { item: Opportunity }) {
  return <dl className={styles.scores}>{scoreFields.map(([name, key]) => (
    <div key={key}><dt>{name}</dt>
      <dd><span className={styles.meter} aria-hidden="true"><span style={{ width: `${item[key] * 20}%` }} /></span>{item[key]} / 5</dd></div>
  ))}</dl>;
}

function CandidateDetail({ candidate, numbers }: { candidate: PocCandidate; numbers: Map<string, number> }) {
  return <>
    <dl className={styles.fields}>
      <div><dt>假設</dt><dd>{candidate.hypothesis}</dd></div>
      <div><dt>證據</dt><dd><EvidenceLinks ids={candidate.evidence_ids} numbers={numbers} />・涵蓋率 {Math.round(candidate.evidence_coverage * 100)}%</dd></div>
      {candidate.unresolved_questions.length > 0 && <div><dt>待釐清</dt><dd><TextList values={candidate.unresolved_questions} /></dd></div>}
    </dl>
    {candidate.claim_assessments.map((claim) => <dl className={styles.fields} key={claim.claim_id}>
      <div><dt>{claim.is_core ? "核心主張" : "輔助主張"}</dt><dd>{claim.statement}</dd></div>
      <div><dt>評估</dt><dd>{label(verdictLabels, claim.verdict)}。{claim.rationale}</dd></div>
      <div><dt>支持</dt><dd><EvidenceLinks ids={claim.supporting_evidence_ids} numbers={numbers} /></dd></div>
      <div><dt>反對</dt><dd><EvidenceLinks ids={claim.opposing_evidence_ids} numbers={numbers} /></dd></div>
    </dl>)}
  </>;
}

function SourceInfo({ source }: { source: SourceDocument }) {
  const url = sourceUrl(source.url);
  return <>
    <p className={styles.muted}>{source.authors_json.join(", ") || "作者未記錄"}
      {url && <>　<a className={styles.link} href={url} target="_blank" rel="noopener noreferrer">開啟原文</a></>}</p>
    {source.raw_summary && <details><summary>摘要</summary><p>{source.raw_summary}</p></details>}
  </>;
}

function TextList({ values }: { values: string[] }) {
  return values.length ? <ul>{values.map((value, index) => <li key={`${index}-${value}`}>{value}</li>)}</ul> : <p className={styles.muted}>未記錄</p>;
}

export function MissionResults({ workspace, onTaskChanged }: { workspace: MissionWorkspaceData; onTaskChanged?: () => void }) {
  const { mission, sources, evidence, opportunities, summary, action_plan: plan, events } = workspace;
  const running = mission.status === "running";
  // A choice lasts for one run; a new run goes back to following the status.
  const [chosen, setChosen] = useState<{ tab: TabId; run: string | null } | null>(null);
  const chosenTab = chosen?.run === workspace.run_started_at ? chosen.tab : null;
  const tab: TabId = chosenTab ?? (mission.status !== "completed" ? "activity" : plan ? "plan" : "decision");
  const timelineRef = useRef<HTMLOListElement>(null);
  const outcomeRef = useRef<HTMLElement>(null);
  const followRef = useRef(true);

  // Following the log must yield to the reader. Once they scroll up to look at
  // something, arriving events stop dragging the page back down; scrolling to
  // the bottom again resumes the follow.
  useEffect(() => {
    function onScroll() {
      const doc = document.documentElement;
      followRef.current = window.innerHeight + window.scrollY >= doc.scrollHeight - 160;
    }
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  // A run starting only re-arms the follow; moving the page before the first
  // event exists would jump to an empty log.
  useEffect(() => {
    if (running) followRef.current = true;
  }, [running]);

  useEffect(() => {
    // The list also holds the in-progress indicator, so an empty run would
    // otherwise scroll to that instead of waiting for real activity.
    if (!running || !followRef.current || !events.length) return;
    follow(timelineRef.current?.lastElementChild, "center");
  }, [events.length, running]);

  // A reader who followed the log to the end wants the outcome next, not the
  // middle of a list that has stopped moving. One who opened a tab stays there.
  const wasRunning = useRef(running);
  useEffect(() => {
    if (wasRunning.current && !running && followRef.current && !chosenTab) follow(outcomeRef.current, "start");
    wasRunning.current = running;
  }, [running, chosenTab]);

  const sourceById = new Map(sources.map((source) => [source.id, source]));
  const ranked = [...evidence].sort((a, b) => b.relevance_score - a.relevance_score);
  const numbers = new Map(ranked.map((card, index) => [card.id, index + 1]));
  const citedSources = new Set(evidence.map((card) => card.source_id));
  const uncited = sources.filter((source) => !citedSources.has(source.id));
  const latestEvent = events.at(-1);
  const decision = summary?.decision;
  const candidates = summary?.poc_candidates ?? [];
  const selected = candidates.find((candidate) => candidate.direction_id === decision?.selected_direction_id);
  // An opportunity carries no direction ID; the two are the same direction only when the names match.
  const unscored = candidates.filter((candidate) => !opportunities.some((item) => item.name === candidate.title));
  // While the log itself is open, repeating its newest line says nothing new.
  // The chosen direction carries the reasoning; without one it stands on its own.
  const scoredSelection = selected && opportunities.some((item) => item.name === selected.title);
  const outcome = running ? (tab === "activity" ? null : latestEvent ? describeEvent(latestEvent) ?? latestEvent.message : "正在啟動…")
    : mission.status !== "completed" ? null
      : summary?.handoff_status === "no_viable_direction" ? "沒有可行的研究方向"
        : decision?.recommendation === "proceed_with_poc" ? "建議進行小規模實驗"
          : decision?.recommendation === "do_not_proceed" ? "不建議進行" : null;

  const tabs: { id: TabId; name: string; count?: number }[] = [
    { id: "plan", name: "任務", count: plan?.tasks_json.length },
    { id: "decision", name: "結論" },
    { id: "evidence", name: "證據", count: evidence.length },
    { id: "activity", name: "紀錄" },
  ];
  const choose = (next: TabId) => setChosen({ tab: next, run: workspace.run_started_at });

  function onTabKey(event: KeyboardEvent) {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    const next = tabs[(tabs.findIndex((item) => item.id === tab) + step + tabs.length) % tabs.length].id;
    choose(next);
    document.getElementById(`tab-${next}`)?.focus();
  }

  // References point across tabs, so the target's tab and row open first.
  function onReference(event: MouseEvent<HTMLElement>) {
    const href = (event.target as Element).closest("a")?.getAttribute("href");
    const target = href?.startsWith("#") ? document.getElementById(href.slice(1)) : null;
    if (!target) return;
    event.preventDefault();
    const panel = target.closest<HTMLElement>("[data-tab]");
    if (panel) choose(panel.dataset.tab as TabId);
    for (let row = target.closest("details"); row; row = row.parentElement?.closest("details") ?? null) row.open = true;
    requestAnimationFrame(() => {
      follow(target, "center");
      target.querySelector<HTMLElement>("summary")?.focus({ preventScroll: true });
    });
  }

  const panel = (id: TabId, content: ReactNode) => (
    <section role="tabpanel" id={id} data-tab={id} aria-labelledby={`tab-${id}`} hidden={tab !== id}>{content}</section>
  );

  return (
    <>
      <section className={styles.outcome} ref={outcomeRef} aria-label="研究狀態" aria-live="polite">
        <span className="status" data-status={mission.status}>{label(missionStatusLabels, mission.status)}</span>
        {outcome && <strong>{outcome}</strong>}
        {workspace.error && <p className={styles.failure}>{workspace.error}</p>}
      </section>
      {(mission.status !== "created" || events.length > 0) && <div onClick={onReference}>
        <div className={styles.tabBar}>
          <div role="tablist" aria-label="研究結果" onKeyDown={onTabKey}>{tabs.map((item) => (
            <button key={item.id} id={`tab-${item.id}`} type="button" role="tab" aria-controls={item.id}
              aria-selected={tab === item.id} tabIndex={tab === item.id ? 0 : -1} onClick={() => choose(item.id)}>
              {item.name}{item.count ? <span>{item.count}</span> : null}
            </button>
          ))}</div>
          {mission.status === "completed" && <p className={styles.exports}>
            <a href={exportUrl(mission.id, "report.md")} title="Markdown">匯出報告</a>
            {plan && <a href={exportUrl(mission.id, "tasks.csv")} title="CSV">匯出任務</a>}
          </p>}
        </div>

        {panel("plan", !plan ? <p className={styles.empty}>{decision?.recommendation === "do_not_proceed" ? "不建議進行，因此沒有實驗任務。" : "還沒有實驗任務"}</p> : <>
          <TaskBoard key={`${plan.id}-${workspace.run_started_at}`} missionId={mission.id} evidence={evidence} sources={sources} onChanged={onTaskChanged} />
          <details className={styles.more}><summary>計畫說明與成功標準</summary>
            <div className={styles.body}><p>{plan.summary}</p><TextList values={plan.success_metrics_json} /></div></details>
        </>)}

        {panel("decision", !decision && !opportunities.length && !candidates.length ? <p className={styles.empty}>還沒有結論</p> : <>
          {decision && !scoredSelection && <p className={styles.rationale}>{decision.rationale}</p>}
          {opportunities.map((item) => {
            const candidate = candidates.find((entry) => entry.title === item.name);
            const isSelected = candidate !== undefined && candidate === selected;
            return <article className={styles.direction} key={item.id}>
              {isSelected && <p className={styles.selected}>選定方向</p>}
              <header><h3 className={styles.clamp}>{item.name}</h3><p><strong>{item.overall_score.toFixed(1)}</strong> / 100</p></header>
              <Scores item={item} />
              <details><summary>評分依據</summary><div className={styles.body}>
                <dl className={styles.fields}>
                  {isSelected && decision && <div><dt>判斷理由</dt><dd>{decision.rationale}</dd></div>}
                  <div><dt>評分理由</dt><dd>{item.rationale}</dd></div>
                  {item.description !== item.name && <div><dt>說明</dt><dd>{item.description}</dd></div>}
                  {!candidate && <div><dt>證據</dt><dd><EvidenceLinks ids={item.related_evidence_ids_json} numbers={numbers} /></dd></div>}
                </dl>
                {candidate && <CandidateDetail candidate={candidate} numbers={numbers} />}
              </div></details>
            </article>;
          })}
          {opportunities.length > 0 && <p className={styles.muted}>總分是效益相對於難度，不是成功機率。</p>}
          {unscored.map((candidate) => <article className={styles.direction} key={candidate.direction_id}>
            <header><h3 className={styles.clamp}>{candidate.title}</h3></header>
            <details><summary>評估內容</summary><div className={styles.body}><CandidateDetail candidate={candidate} numbers={numbers} /></div></details>
          </article>)}
        </>)}

        {panel("evidence", <>
          {!sources.length && !evidence.length && <p className={styles.empty}>還沒有證據</p>}
          <div className={styles.rows}>{ranked.map((card, index) => {
            const source = sourceById.get(card.source_id);
            const fields = [["問題", card.problem], ["方法", card.method], ["評測基準", card.benchmark],
              ["結果", card.result], ["限制", card.limitation]] as const;
            const missing = fields.filter(([, value]) => !value).map(([name]) => name);
            return <details key={card.id} id={`evidence-${card.id}`}>
              <summary className={styles.row}>
                <span className={styles.number}>{index + 1}</span>
                <span className={styles.rowTitle}>{source?.title ?? card.problem ?? "證據"}</span>
                <span className={styles.muted}>{source ? label(sourceLabels, source.source_type) : "來源不明"}</span>
                <span className={styles.relevance}>相關 {Math.round(card.relevance_score * 100)}%</span>
              </summary>
              <div className={styles.body}>
                {source && <SourceInfo source={source} />}
                <dl className={styles.fields}>
                  {fields.map(([name, value]) => value && <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}
                  {missing.length > 0 && <div><dt>未擷取</dt><dd className={styles.muted}>{missing.join("、")}</dd></div>}
                  {card.technology_tags_json.length > 0 && <div><dt>技術</dt><dd>{card.technology_tags_json.join("、")}</dd></div>}
                  <div><dt>原文引用</dt><dd>{card.evidence_snippets_json.map((snippet, position) => <blockquote key={position}>{snippet}</blockquote>)}</dd></div>
                  <div><dt>擷取可信度</dt><dd>{Math.round(card.extraction_confidence * 100)}%</dd></div>
                  <div><dt>編號</dt><dd className={styles.id}>證據 {card.id}<br />來源 {card.source_id}</dd></div>
                </dl>
              </div>
            </details>;
          })}</div>
          {uncited.length > 0 && <details className={styles.more}><summary>其他資料來源（{uncited.length}）</summary>
            <div className={styles.body}>{uncited.map((source) => <article key={source.id}><h3>{source.title}</h3><SourceInfo source={source} /></article>)}</div>
          </details>}
        </>)}

        {panel("activity", <>
          {!events.length && !running && <p className={styles.empty}>還沒有紀錄</p>}
          <ol className={styles.timeline} ref={timelineRef} aria-live={running ? "polite" : "off"}>{events.map((event, index) => <li key={event.id} className={running && index === events.length - 1 ? styles.newest : undefined}>
            <details><summary className={styles.row}>
              <time dateTime={event.created_at}>{new Date(event.created_at).toLocaleString("zh-TW", { timeZone: "Asia/Taipei", hour12: false, month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" })}</time>
              <span className={styles.agent}>{label(agentLabels, event.agent_name)}</span>
              <span className={styles.rowTitle}>{describeEvent(event) ?? event.message}</span>
            </summary>
            <div className={styles.body}><p className={styles.muted}>{event.event_type}：{event.message}</p>
              {Array.isArray(event.metadata.queries) && <TextList values={event.metadata.queries.filter((value): value is string => typeof value === "string")} />}
            </div></details>
          </li>)}
          {running && <li className={styles.working} aria-hidden="true"><span /><span /><span /></li>}</ol>
        </>)}
      </div>}
    </>
  );
}
