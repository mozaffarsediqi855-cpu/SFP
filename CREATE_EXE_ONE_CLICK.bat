@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo ==========================================
echo   SFP Finance Pro - One Click EXE Builder
echo ==========================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [1/6] Creating virtual environment...
    py -m venv .venv
    if errorlevel 1 (
        echo [FAILED] Could not create virtual environment.
        pause
        exit /b 1
    )
) else (
    echo [1/6] Virtual environment already exists.
)

echo [2/6] Upgrading pip...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :failed

echo [3/6] Installing dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :failed

".venv\Scripts\python.exe" -m pip install pyinstaller cryptography
if errorlevel 1 goto :failed

if not exist "license\public.pem" (
    echo.
    echo [ERROR] license\public.pem was not found.
    echo Put the CUSTOMER-SIDE public.pem in:
    echo %CD%\license\public.pem
    echo.
    pause
    exit /b 1
)

echo [4/6] Cleaning old build...
if exist build rmdir /S /Q build
if exist dist rmdir /S /Q dist

echo [5/6] Building EXE...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean "SFP Finance Pro.spec"
if errorlevel 1 goto :failed

echo.
echo [6/6] Build completed successfully.
echo.
echo Output:
echo dist\SFP Finance Pro\SFP Finance Pro.exe
echo.
echo IMPORTANT:
echo The build includes license\public.pem.
echo Do NOT include private.pem in the customer application.
echo.
pause
exit /b 0

:failed
echo.
echo [FAILED] Build process stopped.
pause
exit /b 1
