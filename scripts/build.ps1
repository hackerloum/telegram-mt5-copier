# scripts/build.ps1
# One-command rebuild: PyInstaller → copy binary → Tauri build
param(
    [switch]$SkipPyInstaller  # pass -SkipPyInstaller to reuse existing server.exe
)

$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$desktop = Join-Path $root "telegram_mt5_desktop"
$tauri   = Join-Path $root "ui"
$binDir  = Join-Path $tauri "src-tauri\binaries"

Write-Host "`n=== TG-MT5 Copier Build ===" -ForegroundColor Cyan

if (-not $SkipPyInstaller) {
    Write-Host "`n[1/3] Building server.exe with PyInstaller..." -ForegroundColor Yellow
    Push-Location $desktop
    .venv\Scripts\pyinstaller server.spec --distpath dist --workpath build_tmp --noconfirm
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
    Pop-Location
    Write-Host "      Done." -ForegroundColor Green
} else {
    Write-Host "`n[1/3] Skipping PyInstaller (using existing server.exe)" -ForegroundColor DarkGray
}

Write-Host "`n[2/3] Copying server.exe to Tauri binaries..." -ForegroundColor Yellow
New-Item -ItemType Directory -Force $binDir | Out-Null
Copy-Item (Join-Path $desktop "dist\server.exe") `
          (Join-Path $binDir "server-x86_64-pc-windows-msvc.exe") -Force
Write-Host "      Done." -ForegroundColor Green

Write-Host "`n[3/3] Building Tauri installer..." -ForegroundColor Yellow
$env:PATH = "$env:USERPROFILE\.cargo\bin;$env:PATH"
Push-Location $tauri
bun run tauri build
if ($LASTEXITCODE -ne 0) { throw "Tauri build failed" }
Pop-Location
Write-Host "      Done." -ForegroundColor Green

$nsis = Get-Item (Join-Path $tauri "src-tauri\target\release\bundle\nsis\*.exe")
Write-Host "`n=== Build complete ===" -ForegroundColor Cyan
Write-Host "Installer: $($nsis.FullName)  ($([math]::Round($nsis.Length/1MB,1)) MB)" -ForegroundColor White
