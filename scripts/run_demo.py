"""一鍵啟動離線展示模式。

用法：python3 scripts/run_demo.py [--check]

只使用 Python 標準函式庫，因為執行時專案套件可能還沒安裝。步驟：

1. 檢查 Python、Node.js 版本與連接埠。
2. 第一次執行時安裝後端與前端套件，並建置前端。
3. 以 DEMO_MODE=true 啟動後端與前端，然後開啟瀏覽器。
4. 按 Ctrl+C 時一併關閉兩個服務。

展示資料存放在 backend/data/demo.db，不會動到平常使用的資料庫，
也不會讀取 backend/.env 內的金鑰去呼叫外部服務。
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
VENV = ROOT / ".venv"
IS_WINDOWS = os.name == "nt"
VENV_PYTHON = VENV / ("Scripts/python.exe" if IS_WINDOWS else "bin/python")

BACKEND_PORT = 8000
FRONTEND_PORT = 3000
API_URL = f"http://127.0.0.1:{BACKEND_PORT}"
APP_URL = f"http://localhost:{FRONTEND_PORT}"
MINIMUM_PYTHON = (3, 11)
MINIMUM_NODE = (20, 9)
STARTUP_TIMEOUT_SECONDS = 90


class SetupError(RuntimeError):
    """使用者可以自行排除的問題，只顯示說明，不顯示追蹤訊息。"""


def check_versions() -> None:
    if sys.version_info[:2] < MINIMUM_PYTHON:
        raise SetupError(
            f"需要 Python 3.11 以上，目前是 {sys.version.split()[0]}。"
            "請至 https://www.python.org/downloads/ 安裝。"
        )
    node = shutil.which("node")
    if node is None or shutil.which("npm") is None:
        raise SetupError(
            "找不到 Node.js，請至 https://nodejs.org/ 安裝 20.9 以上版本。"
        )
    version = subprocess.run(
        [node, "--version"], capture_output=True, text=True, check=True
    ).stdout.strip()
    if tuple(int(part) for part in version.lstrip("v").split(".")[:2]) < MINIMUM_NODE:
        raise SetupError(f"需要 Node.js 20.9 以上，目前是 {version}。")


def check_port(port: int) -> None:
    for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(family, socket.SOCK_STREAM) as probe:
                probe.settimeout(1)
                in_use = probe.connect_ex((host, port)) == 0
        except OSError:
            continue
        if in_use:
            raise SetupError(
                f"連接埠 {port} 已被其他程式使用，請先關閉該程式再重新執行。"
            )


def run(command: list[str], cwd: Path, env: dict[str, str] | None = None) -> None:
    try:
        subprocess.run(command, cwd=cwd, env=env, check=True)
    except subprocess.CalledProcessError as error:
        raise SetupError(f"指令執行失敗：{' '.join(command)}") from error


def fingerprint(*paths: Path) -> str:
    """檔案內容的雜湊值，用來判斷是否需要重新安裝或建置。"""

    digest = hashlib.sha256()
    for path in paths:
        files = sorted(path.rglob("*")) if path.is_dir() else [path]
        for file in files:
            if file.is_file():
                digest.update(file.relative_to(ROOT).as_posix().encode())
                digest.update(file.read_bytes())
    return digest.hexdigest()


def once(marker: Path, value: str, message: str, action) -> None:
    """內容沒有改變就略過，讓第二次啟動不必重新安裝。"""

    if marker.exists() and marker.read_text() == value:
        return
    print(message, flush=True)
    action()
    marker.write_text(value)


def prepare(npm: str, build_env: dict[str, str]) -> None:
    if not VENV_PYTHON.exists():
        print("建立 Python 虛擬環境…", flush=True)
        run([sys.executable, "-m", "venv", str(VENV)], ROOT)
    requirements = BACKEND / "requirements.txt"
    once(
        VENV / ".demo-requirements",
        fingerprint(requirements),
        "安裝後端套件（第一次需要幾分鐘）…",
        lambda: run(
            [str(VENV_PYTHON), "-m", "pip", "install", "-q", "-r", str(requirements)],
            ROOT,
        ),
    )
    lockfile = FRONTEND / "package-lock.json"
    modules = FRONTEND / "node_modules"
    if not modules.exists():
        print("安裝前端套件（第一次需要幾分鐘）…", flush=True)
        run([npm, "ci", "--no-audit", "--no-fund"], FRONTEND)
    once(
        modules / ".demo-build",
        fingerprint(
            lockfile,
            FRONTEND / "next.config.ts",
            *(FRONTEND / name for name in ("app", "components", "lib", "types")),
        ),
        "建置前端畫面…",
        lambda: run([npm, "run", "build"], FRONTEND, build_env),
    )
    if not (FRONTEND / ".next" / "BUILD_ID").exists():
        run([npm, "run", "build"], FRONTEND, build_env)


def start(command: list[str], cwd: Path, env: dict[str, str]) -> subprocess.Popen:
    # 各自成為獨立的程序群組，關閉時才能連同子程序一起結束。
    options = (
        {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
        if IS_WINDOWS
        else {"start_new_session": True}
    )
    return subprocess.Popen(command, cwd=cwd, env=env, **options)


def stop(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if IS_WINDOWS:
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(process.pid)],
            capture_output=True,
            check=False,
        )
    else:
        os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()


def wait_until_ready(url: str, process: subprocess.Popen, name: str) -> None:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise SetupError(f"{name}啟動失敗，請查看上方的錯誤訊息。")
        try:
            with urllib.request.urlopen(url, timeout=2):
                return
        except OSError:
            time.sleep(0.5)
    raise SetupError(f"{name}在 {STARTUP_TIMEOUT_SECONDS} 秒內沒有回應。")


def interrupt(*_: object) -> None:
    raise KeyboardInterrupt


def main() -> int:
    parser = argparse.ArgumentParser(description="一鍵啟動離線展示模式")
    parser.add_argument(
        "--check", action="store_true", help="啟動並確認兩個服務正常後立即關閉"
    )
    options = parser.parse_args()

    # 直接關閉終端機視窗時收到的是 SIGHUP。若不處理，兩個服務會留在背景
    # 佔用連接埠，下次就無法啟動。
    for name in ("SIGINT", "SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), interrupt)

    processes: list[subprocess.Popen] = []
    try:
        check_versions()
        check_port(BACKEND_PORT)
        check_port(FRONTEND_PORT)
        npm = shutil.which("npm") or "npm"
        node = shutil.which("node") or "node"
        frontend_env = {**os.environ, "NEXT_PUBLIC_API_URL": API_URL}
        prepare(npm, frontend_env)

        database = BACKEND / "data" / "demo.db"
        database.parent.mkdir(parents=True, exist_ok=True)
        backend_env = {
            **os.environ,
            "DEMO_MODE": "true",
            "DATABASE_URL": f"sqlite:///{database.as_posix()}",
            "CORS_ORIGINS": f'["{APP_URL}"]',
        }
        print("啟動後端與前端…", flush=True)
        backend = start(
            [
                *(str(VENV_PYTHON), "-m", "uvicorn", "app.main:app"),
                *("--port", str(BACKEND_PORT), "--log-level", "warning"),
            ],
            BACKEND,
            backend_env,
        )
        processes.append(backend)
        frontend = start(
            [
                *(node, str(FRONTEND / "node_modules/next/dist/bin/next"), "start"),
                *("--port", str(FRONTEND_PORT), "--hostname", "127.0.0.1"),
            ],
            FRONTEND,
            frontend_env,
        )
        processes.append(frontend)
        wait_until_ready(f"{API_URL}/health", backend, "後端")
        wait_until_ready(APP_URL, frontend, "前端")

        if options.check:
            print("檢查完成：後端與前端都能正常啟動。")
            return 0
        print(f"\n已啟動。瀏覽器若沒有自動開啟，請前往 {APP_URL}")
        print("要結束時，請回到這個視窗按 Ctrl+C。\n", flush=True)
        webbrowser.open(APP_URL)
        while all(process.poll() is None for process in processes):
            time.sleep(1)
        raise SetupError("其中一個服務意外停止，請查看上方的錯誤訊息。")
    except KeyboardInterrupt:
        print("\n正在關閉…")
        return 0
    except SetupError as error:
        print(f"\n無法啟動：{error}", file=sys.stderr)
        return 1
    finally:
        for process in reversed(processes):
            stop(process)


if __name__ == "__main__":
    raise SystemExit(main())
