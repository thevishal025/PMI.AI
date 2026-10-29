@echo off
setlocal
cd /d "%~dp0"

echo ===================================================
echo   Starting PMI.AI - Personalized Movie Intelligence
echo ===================================================

if not exist .venv (
    echo [.venv not found] Creating virtual environment...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Python not found on PATH or failed to create venv.
        pause
        exit /b 1
    )
    echo Installing dependencies...
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
)

if not exist .env (
    if exist .env.example (
        echo [.env not found] Copying .env.example to .env...
        copy .env.example .env
    )
)

echo.
echo Application server starting at: http://127.0.0.1:5000
echo Press Ctrl+C in this terminal window to stop the server.
echo.

.\.venv\Scripts\python.exe app.py
pause
