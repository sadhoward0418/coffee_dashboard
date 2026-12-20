<#
.SYNOPSIS
    Check/create the coffee_dash virtual environment, install missing packages, and activate it.

.DESCRIPTION
    [IMPORTANT: How to run]
    To keep the virtual environment active in your CURRENT terminal,
    run with a leading dot and space (dot-sourcing):

        . .\setup_env.ps1

    (Without the leading ". ", the terminal will exit (coffee_dash) after the script finishes!)

    [If PowerShell blocks script execution]
    Run this once in your terminal:
        Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
#>

$ProjectRoot = $PSScriptRoot
Set-Location -Path $ProjectRoot

$VenvDir = Join-Path $ProjectRoot "coffee_dash"
$PythonExe = Join-Path $VenvDir "Scripts\python.exe"
$ActivateScript = Join-Path $VenvDir "Scripts\Activate.ps1"

# 1. Check if coffee_dash venv exists and contains python.exe
if (-not (Test-Path $PythonExe)) {
    Write-Host "=== Complete coffee_dash venv not found. Creating with uv... ===" -ForegroundColor Yellow
    if (Test-Path $VenvDir) {
        Remove-Item -Recurse -Force $VenvDir
    }
    uv venv coffee_dash
} else {
    Write-Host "=== Existing coffee_dash venv found. Skipping rebuild. ===" -ForegroundColor Green
}

# 2. Check and install missing packages (no rebuild/uninstall)
$ReqFiles = @("requirements.txt", "coffee_api/requirements.txt")
foreach ($Req in $ReqFiles) {
    $ReqPath = Join-Path $ProjectRoot $Req
    if (Test-Path $ReqPath) {
        $CheckOutput = uv pip install --python $PythonExe --dry-run -r $ReqPath 2>&1 | Out-String
        if ($CheckOutput -match "Would install|Would uninstall") {
            Write-Host "=== Missing packages detected in $Req. Installing... ===" -ForegroundColor Yellow
            uv pip install --python $PythonExe -r $ReqPath
        } else {
            Write-Host "=== $Req packages are already satisfied. ===" -ForegroundColor Green
        }
    }
}

# 3. Activate coffee_dash in the current terminal
if (Test-Path $ActivateScript) {
    Write-Host "=== Activating coffee_dash virtual environment... ===" -ForegroundColor Cyan
    & $ActivateScript
    Write-Host "Done! This terminal is now inside (coffee_dash)." -ForegroundColor Green
    Write-Host "Tip: Run .\start_all.ps1 to launch API and Dashboard." -ForegroundColor Gray
} else {
    Write-Host "ERROR: Activate script not found at $ActivateScript" -ForegroundColor Red
}