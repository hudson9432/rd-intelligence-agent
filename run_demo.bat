@echo off
rem Windows: double-click to start the offline demo.
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python scripts\run_demo.py %*
) else (
  py -3 scripts\run_demo.py %*
)
if errorlevel 1 pause
