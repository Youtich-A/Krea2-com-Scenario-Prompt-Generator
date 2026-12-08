@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if exist "Krea2-com-Scenario-Prompt-Generator.exe" (
    "Krea2-com-Scenario-Prompt-Generator.exe" %*
    if errorlevel 1 pause
    exit /b
)
where py >nul 2>&1
if not errorlevel 1 (
    py -3 "%~dp0app.py" %*
    if errorlevel 1 pause
    exit /b
)
where python >nul 2>&1
if not errorlevel 1 (
    python "%~dp0app.py" %*
    if errorlevel 1 pause
    exit /b
)
echo Python 3.10 or newer is required for the source package.
echo You can also use the Windows x64 release EXE.
pause
exit /b 1
