"""Export a mission as a Markdown report and its tasks as CSV.

Read-only: both take what the API already returns and change nothing. Missing
values are written as missing rather than filled in.
"""

from __future__ import annotations

import csv
import io

from app.schemas.mission_workspace import MissionWorkspace
from app.schemas.run_report import RunReport
from app.schemas.task_board import TaskBoard, TaskState

STATE_LABELS = {
    TaskState.DONE: "已完成",
    TaskState.READY: "可以開始",
    TaskState.LOCKED: "等待前置任務",
}
STAGE_LABELS = {
    "search": "搜尋資料",
    "evidence": "整理證據",
    "analysis": "分析方向",
    "decision": "可行性判斷",
    "action": "實驗規劃",
}
RECOMMENDATION_LABELS = {
    "proceed_with_poc": "建議進行小規模實驗",
    "do_not_proceed": "不建議進行",
}
_NOT_RECORDED = "未記錄"
_CSV_COLUMNS = (
    "順序",
    "任務編號",
    "任務名稱",
    "狀態",
    "優先順序",
    "預估時數",
    "前置任務編號",
    "尚未完成的前置任務",
    "對應項目編號",
    "對應項目內容",
    "證據編號",
    "完成時間（UTC）",
)


def render_tasks_csv(board: TaskBoard) -> str:
    """One row per task. Starts with a BOM so Excel reads the Chinese text."""

    buffer = io.StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer)
    writer.writerow(_CSV_COLUMNS)
    for index, task in enumerate(board.tasks, start=1):
        writer.writerow(
            [
                index,
                *map(
                    _spreadsheet_safe,
                    (
                        task.id,
                        task.title,
                        STATE_LABELS[task.state],
                        task.priority,
                    ),
                ),
                f"{task.estimated_hours:g}",
                *map(
                    _spreadsheet_safe,
                    (
                        "; ".join(item.id for item in task.dependencies),
                        "; ".join(item.id for item in task.blocked_by),
                        task.addresses,
                        task.addresses_text or _NOT_RECORDED,
                        "; ".join(str(item) for item in task.evidence_ids),
                        task.completed_at.isoformat() if task.completed_at else "",
                    ),
                ),
            ]
        )
    return buffer.getvalue()


def _spreadsheet_safe(value: str) -> str:
    """Titles can come from a model or a web page; never let one be a formula."""

    return f"'{value}" if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value


def render_markdown_report(
    workspace: MissionWorkspace,
    *,
    board: TaskBoard | None,
    run_report: RunReport | None,
    offline: bool,
) -> str:
    mission = workspace.mission
    lines = [f"# {mission.title}", "", f"研究目標：{mission.goal}", ""]
    if offline:
        lines += [
            "> 本報告由離線模式產生。資料來源是 arXiv 與 GitHub 的真實存檔，"
            "分析文字、評分與工時由固定規則產生，不是即時搜尋或 AI 推論的結果。",
            "",
        ]
    if workspace.error:
        lines += [f"執行失敗：{workspace.error}", ""]

    lines += ["## 可行性判斷", ""]
    decision = workspace.summary.decision if workspace.summary else None
    if decision is None:
        lines += ["本次執行沒有產生判斷。", ""]
    else:
        lines += [
            f"**{RECOMMENDATION_LABELS[decision.recommendation]}**",
            "",
            decision.rationale,
            "",
        ]

    lines += ["## 實驗執行計畫", ""]
    if board is None:
        lines += ["本次執行沒有實驗計畫。", ""]
    else:
        lines += [
            f"{board.plan_title}",
            "",
            f"進度：{board.progress_percent}%"
            f"（{board.done_count} / {board.total_count} 項完成）",
            "",
        ]
        for index, task in enumerate(board.tasks, start=1):
            mark = "x" if task.state is TaskState.DONE else " "
            lines.append(
                f"- [{mark}] {index}. {task.title}（{STATE_LABELS[task.state]}）"
            )
            if task.dependencies:
                names = "、".join(item.title for item in task.dependencies)
                lines.append(f"  - 前置任務：{names}")
            lines.append(f"  - 對應項目：{task.addresses_text or _NOT_RECORDED}")
            if task.evidence_ids:
                ids = "、".join(f"`{item}`" for item in task.evidence_ids)
                lines.append(f"  - 證據：{ids}")
        lines.append("")

    lines += ["## 研究證據", ""]
    sources = {source.id: source for source in workspace.sources}
    if not workspace.evidence:
        lines += ["沒有儲存任何證據。", ""]
    for card in workspace.evidence:
        source = sources.get(card.source_id)
        title = source.title if source else _NOT_RECORDED
        lines += [
            f"### {title}",
            "",
            f"- 證據編號：`{card.id}`",
            f"- 來源：{source.url if source else _NOT_RECORDED}",
            f"- 限制：{card.limitation or _NOT_RECORDED}",
            "",
        ]
        for snippet in card.evidence_snippets_json:
            lines += [f"> {' '.join(snippet.split())}", ""]

    lines += ["## 執行紀錄", ""]
    if run_report is None:
        lines += ["尚未執行。", ""]
    else:
        lines += ["| 階段 | 執行輪數 | 耗時（秒） |", "| --- | --- | --- |"]
        lines += [
            f"| {STAGE_LABELS[item.stage]} | {item.rounds} | {item.seconds:.3f} |"
            for item in run_report.stages
        ]
        lines += ["", f"總耗時 {run_report.total_seconds:.3f} 秒。", ""]
        if run_report.anomalies:
            lines += ["異常與降級紀錄：", ""]
            lines += [
                f"- [{item.severity}] {item.event_type}：{item.message}"
                for item in run_report.anomalies
            ]
        else:
            lines.append("沒有異常紀錄。")
        lines.append("")
    return "\n".join(lines)
