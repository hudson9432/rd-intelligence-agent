"""期末專題的兩組實驗。

用法（在專案根目錄）：

    .venv/bin/python -m pip install -r experiments/requirements.txt
    .venv/bin/python experiments/run_experiments.py

實驗一把研究流程放進五種情境，確認它該產生計畫時產生、該停止時停止。
實驗二檢查任務相依規則，包含固定情境與隨機計畫，並測量規模與耗時。

所有數字都是當次執行的結果，會寫入 experiments/results/。整個過程使用
離線資料與記憶體資料庫，不連線、不需要金鑰，也不會動到既有資料。
耗時代表「離線模式在這台電腦上」的時間，不代表使用真實 AI 模型的時間。
"""

from __future__ import annotations

import csv
import os
import platform
import random
import statistics
import sys
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "experiments" / "results"

# 必須在載入 app 之前設定，否則會讀到 backend/.env 的真實設定。
os.environ.update(
    DEMO_MODE="true",
    DATABASE_URL="sqlite+pysqlite://",
    SOURCE_MIN_REQUEST_INTERVAL_SECONDS="0",
    LLM_MIN_REQUEST_INTERVAL_SECONDS="0",
    LOG_LEVEL="ERROR",
)
sys.path.insert(0, str(ROOT / "backend"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from app.agents.orchestrator import WorkflowStageError, WorkflowStages  # noqa: E402
from app.db.session import (  # noqa: E402
    create_database_engine,
    create_session_factory,
    init_db,
)
from app.schemas.mission_workspace import MissionWorkspace  # noqa: E402
from app.schemas.research_mission import ResearchMissionCreate  # noqa: E402
from app.schemas.run_report import RunReport  # noqa: E402
from app.schemas.task_board import TaskState  # noqa: E402
from app.schemas.workflow import WorkflowRunResult  # noqa: E402
from app.services.export import STAGE_LABELS  # noqa: E402
from app.services.mission import MissionService  # noqa: E402
from app.services.mission_workspace import MissionWorkspaceService  # noqa: E402
from app.services.run_report import build_run_report  # noqa: E402
from app.services.task_board import TaskBoardService  # noqa: E402
from app.services.task_graph import (  # noqa: E402
    DependentTasksCompletedError,
    TaskGraph,
    TaskLockedError,
    find_problems,
)
from app.services.workflow import WorkflowService, default_stages  # noqa: E402

RAG_GOAL = (
    "檢索增強生成（RAG）技術是否足夠可靠，可以應用於問答系統？"
    "（Is retrieval augmented generation reliable enough for question answering?）"
)
UNRELATED_GOAL = "Assess medieval crop rotation records."

REPEATS = 20
RANDOM_PLANS = 1000
RANDOM_SEED = 20261228
SCALES = (10, 100, 1000, 5000)

GREEN, RED, INK, MUTED, GRID = "#2d7d56", "#b3392c", "#18271f", "#5c6962", "#dfe4df"


# ------------------------------------------------------------------ 實驗一


class BrokenEvidenceStage:
    """模擬外部服務在整理證據時中斷。"""

    def extract(self, **_: object) -> list:
        raise WorkflowStageError("模擬：外部服務沒有回應")


@dataclass
class Run:
    result: WorkflowRunResult
    workspace: MissionWorkspace
    report: RunReport


@contextmanager
def workflow_session():
    engine = create_database_engine("sqlite+pysqlite://", in_memory=True)
    init_db(engine)
    try:
        with create_session_factory(engine)() as session:
            yield session
    finally:
        engine.dispose()


def run_workflow(session, goal: str, *, limit: int = 2, broken: bool = False) -> Run:
    stages = default_stages(session)
    if broken:
        stages = WorkflowStages(
            search=stages.search,
            evidence=BrokenEvidenceStage(),
            analysis=stages.analysis,
            decision=stages.decision,
            action=stages.action,
        )
    mission = MissionService(session).create(
        ResearchMissionCreate(title="實驗", goal=goal)
    )
    result = WorkflowService(session, stages=stages, max_iterations=limit).run(
        mission.id
    )
    workspace = MissionWorkspaceService(session).get(mission.id)
    report = build_run_report(workspace.events, run_started_at=workspace.run_started_at)
    assert report is not None
    return Run(result, workspace, report)


def rounds(run: Run) -> int:
    return sum(
        event.event_type == "sources_retrieved" for event in run.workspace.events
    )


def has_event(run: Run, event_type: str) -> bool:
    return any(event.event_type == event_type for event in run.workspace.events)


@dataclass
class WorkflowScenario:
    name: str
    expected: str
    options: dict
    check: Callable[[Run], bool]


WORKFLOW_SCENARIOS = [
    WorkflowScenario(
        "正常取得研究資料",
        "完成，並產生實驗計畫",
        {"goal": RAG_GOAL},
        lambda run: (
            run.result.status == "completed"
            and bool(run.workspace.action_plan and run.workspace.action_plan.tasks_json)
        ),
    ),
    WorkflowScenario(
        "研究證據不足",
        "自動進行補充搜尋",
        {"goal": UNRELATED_GOAL, "limit": 1},
        lambda run: has_event(run, "targeted_research_started") and rounds(run) == 2,
    ),
    WorkflowScenario(
        "達到搜尋次數上限",
        "補充 2 輪後停止並作結",
        {"goal": UNRELATED_GOAL, "limit": 2},
        lambda run: (
            rounds(run) == 3
            and has_event(run, "research_budget_exhausted")
            and run.result.status == "completed"
        ),
    ),
    WorkflowScenario(
        "外部服務失敗",
        "標示失敗，並記錄發生階段",
        {"goal": RAG_GOAL, "broken": True},
        lambda run: (
            run.workspace.mission.status == "failed"
            and [(item.severity, item.stage) for item in run.report.anomalies]
            == [("error", "evidence")]
        ),
    ),
    WorkflowScenario(
        "無可行研究方向",
        "不建議進行，且沒有計畫",
        {"goal": UNRELATED_GOAL},
        lambda run: (
            run.result.decision is not None
            and run.result.decision.recommendation == "do_not_proceed"
            and run.workspace.action_plan is None
        ),
    ),
]


def experiment_workflow() -> tuple[list[dict], list[dict]]:
    outcomes, timings = [], []
    for scenario in WORKFLOW_SCENARIOS:
        passed, totals = 0, []
        for attempt in range(1, REPEATS + 1):
            with workflow_session() as session:
                run = run_workflow(session, **scenario.options)
            passed += scenario.check(run)
            totals.append(run.report.total_seconds * 1000)
            timings += [
                {
                    "情境": scenario.name,
                    "次數": attempt,
                    "階段": STAGE_LABELS[stage.stage],
                    "執行輪數": stage.rounds,
                    "耗時毫秒": round(stage.seconds * 1000, 3),
                }
                for stage in run.report.stages
            ]
        outcomes.append(
            {
                "情境": scenario.name,
                "預期行為": scenario.expected,
                "執行次數": REPEATS,
                "符合預期次數": passed,
                "搜尋輪數": rounds(run),
                "證據張數": len(run.workspace.evidence),
                "總耗時中位數毫秒": round(statistics.median(totals), 1),
            }
        )
    return outcomes, timings


# ------------------------------------------------------------------ 實驗二


def expects(error: type[Exception], action: Callable[[], object]) -> bool:
    try:
        action()
    except error:
        return True
    return False


def codes(ids: list[str], dependencies: dict[str, list[str]]) -> set[str]:
    return {problem.code for problem in find_problems(ids, dependencies)}


def finish_in_order(graph: TaskGraph) -> list[int]:
    done: frozenset[str] = frozenset()
    progress = [0]
    for task in graph.order():
        done = graph.complete(task, done)
        progress.append(graph.progress_percent(done))
    return progress


def experiment_rules() -> list[dict]:
    ids = ["A", "B", "C", "D"]
    diamond = {"B": ["A"], "C": ["A"], "D": ["B", "C"]}
    graph = TaskGraph(ids, diamond)
    checks = [
        ("依照順序完成任務", "每一步都允許", lambda: finish_in_order(graph)[-1] == 100),
        (
            "前置任務尚未完成",
            "拒絕，並指出缺少哪一項",
            lambda: (
                expects(TaskLockedError, lambda: graph.complete("D", {"A", "B"}))
                and graph.blocked_by("D", {"A", "B"}) == ["C"]
            ),
        ),
        (
            "取消已被依賴的任務",
            "拒絕，須先取消後續任務",
            lambda: expects(
                DependentTasksCompletedError, lambda: graph.reopen("A", {"A", "B"})
            ),
        ),
        (
            "任務依賴自己",
            "偵測並拒絕整份計畫",
            lambda: codes(["A"], {"A": ["A"]}) == {"self_dependency"},
        ),
        (
            "引用不存在的任務",
            "偵測並拒絕整份計畫",
            lambda: codes(["A"], {"A": ["X"]}) == {"unknown_dependency"},
        ),
        (
            "任務互相等待（循環）",
            "偵測並拒絕整份計畫",
            lambda: (
                codes(["A", "B"], {"A": ["B"], "B": ["A"]}) == {"cyclic_dependency"}
            ),
        ),
        (
            "全部任務完成",
            "只有全部完成時才是 100%",
            lambda: finish_in_order(graph) == [0, 25, 50, 75, 100],
        ),
    ]
    return [
        {"情境": name, "預期行為": expected, "符合預期": "是" if check() else "否"}
        for name, expected, check in checks
    ]


def has_cycle(ids: list[str], dependencies: dict[str, list[str]]) -> bool:
    """對照組：逐一走訪找環。與系統採用的入度演算法是不同的方法。"""

    def reaches_itself(start: str) -> bool:
        seen: set[str] = set()
        stack = list(dependencies[start])
        while stack:
            current = stack.pop()
            if current == start:
                return True
            if current not in seen:
                seen.add(current)
                stack.extend(dependencies[current])
        return False

    return any(reaches_itself(task) for task in ids)


def experiment_random_plans() -> list[dict]:
    """用獨立寫成的對照方法，檢查系統對隨機計畫的判斷。"""

    generator = random.Random(RANDOM_SEED)
    tally = {
        "有循環的計畫": [0, 0],
        "沒有循環的計畫": [0, 0],
        "鎖定狀態判斷": [0, 0],
    }

    def record(name: str, agrees: bool) -> None:
        tally[name][0] += 1
        tally[name][1] += agrees

    for _ in range(RANDOM_PLANS):
        size = generator.randint(2, 12)
        ids = [f"T{number}" for number in range(size)]
        edges: dict[str, list[str]] = {task: [] for task in ids}
        for _ in range(generator.randint(0, size * 2)):
            task, dependency = generator.sample(ids, 2)
            if dependency not in edges[task]:
                edges[task].append(dependency)

        cyclic = has_cycle(ids, edges)
        detected = "cyclic_dependency" in codes(ids, edges)
        record("有循環的計畫" if cyclic else "沒有循環的計畫", detected == cyclic)
        if cyclic or detected:
            continue
        graph = TaskGraph(ids, edges)
        done = {task for task in ids if generator.random() < 0.5}
        for task in ids:
            expected = (
                TaskState.DONE
                if task in done
                else TaskState.READY
                if all(dependency in done for dependency in edges[task])
                else TaskState.LOCKED
            )
            record("鎖定狀態判斷", graph.state_of(task, done) is expected)
    return [
        {"檢查項目": name, "檢查次數": total, "與對照方法一致次數": agreed}
        for name, (total, agreed) in tally.items()
    ]


def experiment_scale() -> list[dict]:
    generator = random.Random(RANDOM_SEED)
    rows = []
    for size in SCALES:
        ids = [f"T{number}" for number in range(size)]
        edges = {
            task: [ids[generator.randrange(index)] for _ in range(min(index, 3))]
            for index, task in enumerate(ids)
        }
        samples = []
        for _ in range(REPEATS):
            started = time.perf_counter()
            TaskGraph(ids, edges).order()
            samples.append((time.perf_counter() - started) * 1000)
        rows.append(
            {
                "任務數": size,
                "相依關係數": sum(len(set(items)) for items in edges.values()),
                "驗證與排序中位數毫秒": round(statistics.median(samples), 3),
            }
        )
    return rows


def experiment_progress() -> list[dict]:
    """實際操作範例計畫，記錄每完成一項後的狀態。"""

    with workflow_session() as session:
        mission_id = run_workflow(session, RAG_GOAL).workspace.mission.id
        service = TaskBoardService(session)
        board = service.get(mission_id)
        rows = []
        while True:
            rows.append(
                {
                    "已完成項數": board.done_count,
                    "進度百分比": board.progress_percent,
                    "已完成": board.done_count,
                    "可以開始": board.ready_count,
                    "等待前置任務": board.locked_count,
                }
            )
            ready = [task for task in board.tasks if task.state is TaskState.READY]
            if not ready:
                return rows
            board = service.set_completed(mission_id, ready[0].id, completed=True)


# ------------------------------------------------------------------ 輸出


def write_csv(name: str, rows: list[dict]) -> None:
    with (RESULTS / name).open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def style_charts() -> None:
    installed = {font.name for font in matplotlib.font_manager.fontManager.ttflist}
    candidates = [
        "PingFang TC",
        "Heiti TC",
        "Microsoft JhengHei",
        "Noto Sans CJK TC",
        "Noto Sans TC",
        "Arial Unicode MS",
    ]
    available = [name for name in candidates if name in installed]
    if not available:
        print("警告：找不到中文字型，圖表中的中文可能無法顯示。", file=sys.stderr)
    plt.rcParams.update(
        {
            "font.family": [*available, "DejaVu Sans"],
            "axes.unicode_minus": False,
            "font.size": 11,
            "text.color": INK,
            "axes.labelcolor": MUTED,
            "axes.edgecolor": GRID,
            "xtick.color": MUTED,
            "ytick.color": INK,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "axes.titlesize": 14,
            "axes.titlepad": 16,
            "savefig.dpi": 200,
            "savefig.bbox": "tight",
        }
    )


def save(figure, name: str) -> None:
    figure.savefig(RESULTS / name, facecolor="white")
    plt.close(figure)


def plot_pass_rate(outcomes: list[dict], rules: list[dict]) -> None:
    rows = [
        *(
            (f"流程｜{row['情境']}", row["符合預期次數"], row["執行次數"])
            for row in outcomes
        ),
        *((f"任務｜{row['情境']}", int(row["符合預期"] == "是"), 1) for row in rules),
    ][::-1]
    figure, axis = plt.subplots(figsize=(9, 5.4))
    rates = [passed / total * 100 for _, passed, total in rows]
    axis.barh(
        [name for name, _, _ in rows],
        rates,
        height=0.55,
        color=[GREEN if rate == 100 else RED for rate in rates],
    )
    for index, (_, passed, total) in enumerate(rows):
        axis.text(rates[index] + 1.5, index, f"{passed}/{total}", va="center")
    axis.set(xlim=(0, 112), xticks=range(0, 101, 25), xlabel="符合預期的比例（%）")
    axis.tick_params(length=0)
    axis.set_title("各測試情境符合預期的比例")
    save(figure, "pass_rate.png")


def plot_stage_time(timings: list[dict]) -> None:
    scenarios = [WORKFLOW_SCENARIOS[0].name, WORKFLOW_SCENARIOS[2].name]
    stages = list(STAGE_LABELS.values())
    figure, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharex=True, sharey=True)
    for axis, scenario in zip(axes, scenarios):
        for index, stage in enumerate(reversed(stages)):
            values = [
                row["耗時毫秒"]
                for row in timings
                if row["情境"] == scenario and row["階段"] == stage
            ]
            if not values:
                axis.text(0, index, " 未執行", va="center", color=MUTED)
                continue
            middle = statistics.median(values)
            axis.barh(index, middle, height=0.55, color=GREEN)
            axis.text(middle, index, f" {middle:.1f}", va="center")
        axis.set_yticks(range(len(stages)), reversed(stages))
        axis.set_xlabel("耗時中位數（毫秒）")
        axis.tick_params(length=0)
        axis.set_title(scenario, fontsize=12)
    axes[0].margins(x=0.15)
    figure.suptitle(
        f"各研究階段執行時間（離線模式，每種情境 {REPEATS} 次）",
        x=0.02,
        ha="left",
        fontweight="bold",
        fontsize=14,
    )
    figure.tight_layout()
    save(figure, "stage_time.png")


def plot_progress(rows: list[dict]) -> None:
    figure, axis = plt.subplots(figsize=(9, 4))
    steps = [row["已完成項數"] for row in rows]
    bottom = [0] * len(rows)
    for name, color, ink in (
        ("已完成", GREEN, "white"),
        ("可以開始", "#e0a93b", INK),
        ("等待前置任務", "#cfd5d0", INK),
    ):
        values = [row[name] for row in rows]
        bars = axis.bar(
            steps,
            values,
            bottom=bottom,
            width=0.62,
            color=color,
            label=name,
            edgecolor="white",
            linewidth=2,
        )
        axis.bar_label(
            bars,
            [str(value) if value else "" for value in values],
            label_type="center",
            color=ink,
        )
        bottom = [low + value for low, value in zip(bottom, values)]
    for row, top in zip(rows, bottom):
        axis.text(
            row["已完成項數"],
            top + 0.15,
            f"{row['進度百分比']}%",
            ha="center",
            fontweight="bold",
        )
    axis.set(xlabel="已完成的任務數", ylabel="任務數", ylim=(0, max(bottom) + 0.9))
    axis.tick_params(length=0)
    axis.legend(ncols=3, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.17))
    axis.set_title("範例計畫：完成任務後的狀態變化與進度")
    save(figure, "task_progress.png")


def main() -> int:
    RESULTS.mkdir(parents=True, exist_ok=True)
    style_charts()

    outcomes, timings = experiment_workflow()
    rules = experiment_rules()
    random_plans = experiment_random_plans()
    scale = experiment_scale()
    progress = experiment_progress()

    write_csv("workflow_scenarios.csv", outcomes)
    write_csv("stage_timings.csv", timings)
    write_csv("task_rules.csv", rules)
    write_csv("random_plans.csv", random_plans)
    write_csv("task_scale.csv", scale)
    write_csv("task_progress.csv", progress)
    write_csv(
        "environment.csv",
        [
            {
                "Python": platform.python_version(),
                "作業系統": f"{platform.system()} {platform.release()}",
                "處理器": platform.machine(),
                "matplotlib": matplotlib.__version__,
                "亂數種子": RANDOM_SEED,
                "重複次數": REPEATS,
            }
        ],
    )
    plot_pass_rate(outcomes, rules)
    plot_stage_time(timings)
    plot_progress(progress)

    for title, rows in (
        ("實驗一：研究流程", outcomes),
        ("實驗二：任務規則", rules),
        ("實驗二：隨機計畫", random_plans),
        ("實驗二：規模", scale),
        ("範例計畫進度", progress),
    ):
        print(f"\n{title}")
        for row in rows:
            print("  " + "，".join(f"{key} {value}" for key, value in row.items()))

    all_passed = (
        all(row["符合預期次數"] == row["執行次數"] for row in outcomes)
        and all(row["符合預期"] == "是" for row in rules)
        and all(row["檢查次數"] == row["與對照方法一致次數"] for row in random_plans)
    )
    print(f"\n{'全部符合預期' if all_passed else '有情境不符合預期'}，結果在 {RESULTS}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
