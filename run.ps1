# PMI.AI PowerShell Runner
$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir

Write-Host "===================================================" -ForegroundColor Cyan
Write-Host "  Starting PMI.AI - Personalized Movie Intelligence" -ForegroundColor Cyan
Write-Host "===================================================" -ForegroundColor Cyan

if (-not (Test-Path ".\.venv")) {
    Write-Host "[.venv not found] Creating virtual environment..." -ForegroundColor Yellow
    python -m venv .venv
    Write-Host "Installing dependencies..." -ForegroundColor Yellow
    & .\.venv\Scripts\python.exe -m pip install -r requirements.txt
}

if (-not (Test-Path ".\.env")) {
    if (Test-Path ".\.env.example") {
        Write-Host "[.env not found] Copying .env.example to .env..." -ForegroundColor Yellow
        Copy-Item .env.example .env
    }
}

Write-Host ""
Write-Host "Application server starting at: http://127.0.0.1:5000" -ForegroundColor Green
Write-Host "Press Ctrl+C to stop the server." -ForegroundColor Gray
Write-Host ""

& .\.venv\Scripts\python.exe app.py
