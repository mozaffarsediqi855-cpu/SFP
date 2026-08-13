@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ==========================================
echo   SFP Finance Pro - EXE Builder
echo ==========================================
echo.

if not exist ".venv\Scripts\python.exe" (
  echo [ERROR] .venv was not found.
  echo Run CREATE_EXE_ONE_CLICK.bat first.
  pause
  exit /b 1
)

if not exist "license\public.pem" (
  echo [ERROR] license\public.pem was not found.
  echo The customer application cannot validate licenses without it.
  pause
  exit /b 1
)

".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean "SFP Finance Pro.spec"

if errorlevel 1 (
  echo.
  echo [FAILED] EXE build failed.
  pause
  exit /b 1
)

echo.
echo [SUCCESS]
echo Output:
echo dist\SFP Finance Pro\SFP Finance Pro.exe
echo.
echo IMPORTANT: license\public.pem has been included.
pause
