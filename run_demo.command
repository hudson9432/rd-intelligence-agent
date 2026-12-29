#!/bin/bash
# macOS：在 Finder 連按兩下即可啟動離線展示。
cd "$(dirname "$0")" || exit 1
for candidate in python3.13 python3.12 python3.11 python3; do
  if command -v "$candidate" >/dev/null 2>&1; then
    "$candidate" scripts/run_demo.py "$@"
    status=$?
    [ $status -ne 0 ] && [ -t 0 ] && read -r -p "按 Enter 關閉視窗…"
    exit $status
  fi
done
echo "找不到 Python 3，請至 https://www.python.org/downloads/ 安裝。"
[ -t 0 ] && read -r -p "按 Enter 關閉視窗…"
exit 1
