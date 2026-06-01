# =====================================================================
# setup-vps.ps1  —  One-time setup for a fresh Windows VPS
# Recreates the Python virtual environment and installs dependencies.
#
# RUN THIS *ON THE VPS*, from inside the telegram_mt5_desktop folder,
# after you have copied the project over and installed Python 3.13.
#
#   cd "C:\Users\Administrator\Documents\telgram copier\telegram_mt5_desktop"
#   powershell -ExecutionPolicy Bypass -File ..\scripts\setup-vps.ps1
# =====================================================================

$ErrorActionPreference = "Stop"

# Resolve the desktop project dir (this script lives in scripts\, sibling of telegram_mt5_desktop)
$root = Split-Path $PSScriptRoot -Parent
$desktop = Join-Path $root "telegram_mt5_desktop"
if (-not (Test-Path $desktop)) { throw "telegram_mt5_desktop folder not found next to scripts\" }

Write-Host "`n=== TG-MT5 Copier — VPS setup ===" -ForegroundColor Cyan
Write-Host "Project: $desktop`n"

# 1. Find Python 3.x
$py = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $py) { throw "Python not found on PATH. Install Python 3.13 from python.org and tick 'Add to PATH'." }
Write-Host "[1/4] Python: $py" -ForegroundColor Yellow
& python --version

# 2. Remove any copied-over venv (it has the old machine's paths baked in)
$venv = Join-Path $desktop ".venv"
if (Test-Path $venv) {
    Write-Host "[2/4] Removing stale .venv copied from another machine..." -ForegroundColor Yellow
    Remove-Item -Recurse -Force $venv
}

# 3. Create a fresh venv
Write-Host "[3/4] Creating fresh virtual environment..." -ForegroundColor Yellow
& python -m venv $venv
if ($LASTEXITCODE -ne 0) { throw "venv creation failed" }

# 4. Install dependencies
Write-Host "[4/4] Installing dependencies (this can take a few minutes)..." -ForegroundColor Yellow
$pip = Join-Path $venv "Scripts\pip.exe"
& $pip install --upgrade pip --quiet
& $pip install -r (Join-Path $desktop "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

Write-Host "`n=== Setup complete ===" -ForegroundColor Green
Write-Host "Next steps:" -ForegroundColor Cyan
Write-Host "  1. Make sure MetaTrader 5 is installed and logged into your broker."
Write-Host "  2. Copy your .env and *.session files into:"
Write-Host "       $env:APPDATA\tg-mt5-copier\   (and \data\ for the database)"
Write-Host "     -- or into $desktop if you run the server directly."
Write-Host "  3. Install the app (TG-MT5 Copier setup.exe) and launch it,"
Write-Host "     OR run the server headless:"
Write-Host "       cd `"$desktop`"; .venv\Scripts\python.exe -m uvicorn server.main:app --port 8765 --host 127.0.0.1"
