# =====================================================================
# update-vps.ps1
# Updates the copier that is already installed on this VPS.
# Keeps .env, the Telegram session, the database, and the Python .venv.
#
#   cd "C:\Users\Administrator\Documents\telegram copier"
#   powershell -ExecutionPolicy Bypass -File .\scripts\update-vps.ps1
#
# Then quit TG-MT5 Copier from the system tray and open it again.
# =====================================================================

$ErrorActionPreference = "Stop"

$root = Split-Path $PSScriptRoot -Parent
$desktop = Join-Path $root "telegram_mt5_desktop"
if (-not (Test-Path $desktop)) { throw "telegram_mt5_desktop folder not found next to scripts\" }

Write-Host "`n=== TG-MT5 Copier - update ===" -ForegroundColor Cyan
Write-Host "Project: $desktop"
Write-Host "Your .env, Telegram login, and trade database stay where they are.`n"

$zip = Join-Path $env:TEMP "tg-mt5-copier-update.zip"
$unpack = Join-Path $env:TEMP "tg-mt5-copier-update"
$url = "https://github.com/hackerloum/telegram-mt5-copier/archive/refs/heads/main.zip"

Write-Host "[1/3] Downloading the latest version..." -ForegroundColor Yellow
if (Test-Path $unpack) { Remove-Item -Recurse -Force $unpack }
Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing
Expand-Archive -Path $zip -DestinationPath $unpack -Force
$source = Get-ChildItem $unpack -Directory | Select-Object -First 1
if (-not $source) { throw "Downloaded archive was empty." }

Write-Host "[2/3] Copying program files and screens..." -ForegroundColor Yellow
$oldScreens = Join-Path $desktop "ui_dist"
if (Test-Path $oldScreens) { Remove-Item -Recurse -Force $oldScreens }
$copyArgs = @(
    (Join-Path $source.FullName "telegram_mt5_desktop"),
    $desktop,
    "/E",
    "/NFL", "/NDL", "/NJH", "/NJS",
    "/XD", ".venv", "data", "__pycache__",
    "/XF", ".env", "*.session", "*.session-journal"
)
$previousPreference = $ErrorActionPreference
$ErrorActionPreference = "Continue"
& robocopy @copyArgs | Out-Host
$copyCode = $LASTEXITCODE
$ErrorActionPreference = $previousPreference
if ($copyCode -ge 8) { throw "Could not copy the updated program files." }

$scriptsDest = Join-Path $root "scripts"
New-Item -ItemType Directory -Force $scriptsDest | Out-Null
Copy-Item (Join-Path $source.FullName "scripts\*") $scriptsDest -Force

Write-Host "[3/3] Installing any new Python libraries into the existing .venv..." -ForegroundColor Yellow
$python = Join-Path $desktop ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "No .venv yet. Run scripts\setup-vps.ps1 once, then run this update again."
}
& $python -m pip install -r (Join-Path $desktop "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

Write-Host "`n=== Update copied ===" -ForegroundColor Green
Write-Host "Right-click the copier icon in the system tray, choose Quit, then open the app again."
Write-Host "Your login and MetaTrader settings are unchanged."
Write-Host "The new screens load after you install TG-MT5 Copier 0.3.0 once. Later updates change the screens from the Update button."
