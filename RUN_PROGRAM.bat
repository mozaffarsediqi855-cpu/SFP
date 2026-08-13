@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist "dist\SFP Finance Pro\SFP Finance Pro.exe" (
  start "" "dist\SFP Finance Pro\SFP Finance Pro.exe"
  exit /b 0
)
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" main.py
) else (
  py -3 main.py 2>nul || python main.py
)
