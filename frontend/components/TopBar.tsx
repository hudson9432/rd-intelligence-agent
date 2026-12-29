"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { getDemoStatus } from "@/lib/api";
import type { DemoStatus } from "@/types/workspace";
import styles from "./topbar.module.css";

/** Shown on every page, because every page shows results that may not be live. */
export function TopBar() {
  const [status, setStatus] = useState<DemoStatus | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    getDemoStatus(controller.signal).then(setStatus, () => {});
    return () => controller.abort();
  }, []);

  const offline = status && (status.mock_llm || status.frozen_sources);
  return (
    <header className={styles.bar}>
      <Link className={styles.brand} href="/">智慧研究決策與實驗任務規劃系統</Link>
      {offline && <details className={styles.mode} aria-label="執行模式">
        <summary>{status.demo_mode ? "離線展示" : "部分離線"}{status.mock_llm && "・非 AI 推論"}</summary>
        <div>
          {status.frozen_sources && <p>資料是真實 arXiv、GitHub 回應的存檔，不是即時搜尋。</p>}
          {status.mock_llm && <p>分析、評分、任務與工時由固定規則產生。</p>}
        </div>
      </details>}
    </header>
  );
}
