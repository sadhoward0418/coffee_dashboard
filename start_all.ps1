<#
.SYNOPSIS
    Open two PowerShell windows to start FastAPI backend and Streamlit dashboard.

.DESCRIPTION
    [How to run]
    Run this from the project root in PowerShell:
        .\start_all.ps1
#>

$ProjectRoot = $PSScriptRoot
Set-Location -Path $ProjectRoot

$PythonExe = Join-Path $ProjectRoot "coffee_dash\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    Write-Host "ERROR: coffee_dash\Scripts\python.exe not found. Run . .\setup_env.ps1 first!" -ForegroundColor Red
    exit 1
}

Write-Host "Starting Window 1: FastAPI backend (http://127.0.0.1:8000/docs)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$ProjectRoot'; .\coffee_dash\Scripts\Activate.ps1; uvicorn main:app --app-dir coffee_api --reload"

# Wait 2 seconds so API starts before the dashboard connects
Start-Sleep -Seconds 2

Write-Host "Starting Window 2: Streamlit dashboard (http://localhost:8501)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$ProjectRoot'; .\coffee_dash\Scripts\Activate.ps1; streamlit run dashboard/dashboard_app.py"