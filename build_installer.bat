@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ==========================================
echo   SFP Finance Pro Installer Builder
echo ==========================================
echo.

if not exist "dist\SFP Finance Pro.exe" (
    echo [ERROR] dist\SFP Finance Pro.exe not found!
    echo Run your build_exe.bat first.
    pause
    exit /b 1
)

where ISCC.exe >nul 2>nul
if %errorlevel%==0 (
    for /f "delims=" %%i in ('where ISCC.exe') do set "ISCC=%%i"
) else (
    if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" (
        set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
    ) else (
        echo [ERROR] ISCC.exe not found. Install Inno Setup 6.
        pause
        exit /b 1
    )
)

echo [OK] Building installer...
echo.

"%ISCC%" "%~dp0SFP_Finance_Pro_Setup.iss"

if errorlevel 1 (
    echo.
    echo [FAILED]
    pause
    exit /b 1
)

echo.
echo [SUCCESS] Installer created in: .\installer_output\
pause