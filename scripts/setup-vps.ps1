# =====================================================================
# setup-vps.ps1 - One-time setup for a fresh Windows VPS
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

Write-Host "`n=== TG-MT5 Copier - VPS setup ===" -ForegroundColor Cyan
Write-Host "Project: $desktop`n"

# 1. Find Python 3.13 or 3.14. MetaTrader5 has no build for 3.15.
$pythonExe = $null
$pyLauncher = Get-Command py -ErrorAction SilentlyContinue
if ($pyLauncher) {
    & py -3.13 -c "import sys" 2>$null
    if ($LASTEXITCODE -eq 0) {
        $pythonExe = (& py -3.13 -c "import sys; print(sys.executable)").Trim()
    }
}
if (-not $pythonExe) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if (-not $cmd) { throw "Python 3.13 64-bit was not found. Install it from python.org and tick Add to PATH." }
    $pythonExe = $cmd.Source
}
$versionLine = & $pythonExe -c "import sys, struct; print(sys.version_info[0], sys.version_info[1], struct.calcsize('P') * 8)"
$parts = $versionLine.Trim().Split(" ")
$major = [int]$parts[0]
$minor = [int]$parts[1]
$bits = [int]$parts[2]
if ($bits -ne 64) { throw "Python is $bits-bit. Install the 64-bit Python 3.13 installer." }
if ($minor -lt 11 -or $minor -gt 14 -or $major -ne 3) {
    throw "Python $major.$minor cannot install MetaTrader5. Install Python 3.13 64-bit."
}
Write-Host "[1/4] Python: $pythonExe ($major.$minor, ${bits}-bit)" -ForegroundColor Yellow

# 2. Remove any copied-over venv (it has the old machine's paths baked in)
$venv = Join-Path $desktop ".venv"
if (Test-Path $venv) {
    Write-Host "[2/4] Removing stale .venv copied from another machine..." -ForegroundColor Yellow
    Remove-Item -Recurse -Force $venv
}

# 3. Create a fresh venv
Write-Host "[3/4] Creating fresh virtual environment..." -ForegroundColor Yellow
& $pythonExe -m venv $venv
if ($LASTEXITCODE -ne 0) { throw "venv creation failed" }

# 4. Install dependencies
Write-Host "[4/4] Installing dependencies (this can take a few minutes)..." -ForegroundColor Yellow
$pip = Join-Path $venv "Scripts\pip.exe"
& $pip install --upgrade pip --quiet
& $pip install -r (Join-Path $desktop "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

Write-Host "`n=== Setup complete ===" -ForegroundColor Green
Write-Host "Next steps:" -ForegroundColor Cyan
Write-Host "  1. Put .env, telegram_mt5_copier.session, and data\copier.sqlite3 inside telegram_mt5_desktop."
Write-Host "  2. Open MetaTrader 5 and log in."
Write-Host "  3. Install TG-MT5 Copier setup.exe, then open it from the Start Menu."
