@echo off
setlocal

:: Change working directory to the directory where this batch script lives (supports local, mapped, and UNC paths)
pushd "%~dp0" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Could not change directory to "%~dp0"
    exit /b 1
)

:: Ensure UTF-8 encoding for redirected Python stdout/stderr
set "PYTHONUTF8=1"

:: Prefer project venv Python (relative to script dir), fall back to system PATH python
if exist "venv\Scripts\python.exe" (
    set "PYTHON_EXE=venv\Scripts\python.exe"
) else (
    set "PYTHON_EXE=python"
)

:: Execute Python script (redirect to separate runner log so cmd.exe does not lock email_saving.log)
"%PYTHON_EXE%" main.py >> task_runner.log 2>&1
set "EXIT_CODE=%ERRORLEVEL%"

popd
exit /b %EXIT_CODE%
