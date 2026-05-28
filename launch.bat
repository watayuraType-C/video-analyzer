@echo off
cd /d "%~dp0"

echo [Video Analyzer] Updating source code from Git...
git pull

:: Check if uv is available
where uv >nul 2>nul
if %ERRORLEVEL% equ 0 (
    echo [Video Analyzer] uv found. Setting up virtual environment...
    if not exist "backend\.venv" (
        uv venv backend\.venv
    )
    echo [Video Analyzer] Installing dependencies with uv...
    uv pip install -r backend\requirements.txt --python backend\.venv
) else (
    echo [Video Analyzer] uv not found. Setting up standard python venv...
    if not exist "backend\.venv" (
        python -m venv backend\.venv
    )
    echo [Video Analyzer] Installing dependencies with pip...
    call backend\.venv\Scripts\activate
    pip install -r backend\requirements.txt
)

echo [Video Analyzer] Activating virtual environment...
call backend\.venv\Scripts\activate

echo [Video Analyzer] Launching Parallel Video Analyzer...
python backend\run_app.py

if %ERRORLEVEL% neq 0 (
    echo [Video Analyzer] Error occurred. Failed to start application.
    pause
)
