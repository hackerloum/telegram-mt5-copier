# Launch the XAUUSD scalping bot.
# First run: creates venv + installs deps. Subsequent runs: just starts the bot.
$ErrorActionPreference = "Stop"
$dir = $PSScriptRoot
$venv = Join-Path $dir ".venv"

if (-not (Test-Path "$venv\Scripts\python.exe")) {
    Write-Host "Creating virtual environment..." -ForegroundColor Yellow
    python -m venv $venv
    & "$venv\Scripts\pip.exe" install --upgrade pip --quiet
    & "$venv\Scripts\pip.exe" install -r (Join-Path $dir "requirements.txt")
}

if (-not (Test-Path (Join-Path $dir ".env"))) {
    Copy-Item (Join-Path $dir ".env.example") (Join-Path $dir ".env")
    Write-Host "Created .env from template — edit it before live use." -ForegroundColor Yellow
}

Write-Host "Starting scalping bot... (Ctrl+C to stop)" -ForegroundColor Cyan
& "$venv\Scripts\python.exe" (Join-Path $dir "bot.py")
