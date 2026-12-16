# Alert the owner's Telegram bot when the copier process is not listening.
# Reads the bot token and chat id from the app database (Risk Settings).
# Does not print those values.
#
# Optional scheduled task, every 2 minutes, from the repo root:
#   $script = "C:\path\to\telegram-mt5-copier\scripts\alert-if-copier-down.ps1"
#   $action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$script`""
#   $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes 2) -RepetitionDuration (New-TimeSpan -Days 9999)
#   Register-ScheduledTask -TaskName "TG-MT5 Copier process watch" -Action $action -Trigger $trigger -User $env:USERNAME

param(
    [int]$Port = 8765
)

$ReadSettingsPy = @'
import sqlite3, sys
conn = sqlite3.connect(sys.argv[1])
wanted = ("telegram_bot_token", "telegram_alert_chat_id")
rows = dict(conn.execute(
    "SELECT key, value FROM settings WHERE key IN (?, ?)",
    wanted,
))
token = rows.get("telegram_bot_token") or ""
chat = rows.get("telegram_alert_chat_id") or ""
sys.stdout.write(token + "\n" + chat)
'@

$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$desktop = Join-Path $root "telegram_mt5_desktop"
$stateDir = Join-Path $env:LOCALAPPDATA "tg-mt5-copier"
$stateFile = Join-Path $stateDir "process-watch.txt"
New-Item -ItemType Directory -Force -Path $stateDir | Out-Null

function Test-CopierUp {
    $client = $null
    try {
        $client = New-Object System.Net.Sockets.TcpClient
        $wait = $client.BeginConnect("127.0.0.1", $Port, $null, $null)
        if (-not $wait.AsyncWaitHandle.WaitOne(1500, $false)) {
            return $false
        }
        $client.EndConnect($wait)
        return $true
    } catch {
        return $false
    } finally {
        if ($client) { $client.Close() }
    }
}

function Read-AlertTarget {
    $db = Join-Path $desktop "data\copier.sqlite3"
    $python = Join-Path $desktop ".venv\Scripts\python.exe"
    if ((Test-Path $db) -and (Test-Path $python)) {
        $raw = & $python -c $ReadSettingsPy $db
        if ($LASTEXITCODE -eq 0 -and $raw) {
            $parts = $raw -split "`n", 2
            if ($parts.Count -ge 2 -and $parts[0].Trim() -and $parts[1].Trim()) {
                return $parts[0].Trim(), $parts[1].Trim()
            }
        }
    }
    $envFile = Join-Path $desktop ".env"
    $token = ""
    $chat = ""
    if (Test-Path $envFile) {
        foreach ($line in Get-Content -LiteralPath $envFile) {
            if ($line -match '^\s*TELEGRAM_BOT_TOKEN=(.*)$') { $token = $Matches[1].Trim() }
            if ($line -match '^\s*TELEGRAM_ALERT_CHAT_ID=(.*)$') { $chat = $Matches[1].Trim() }
        }
    }
    return $token, $chat
}

function Send-Bot([string]$Token, [string]$ChatId, [string]$Text) {
    if (-not $Token -or -not $ChatId) {
        Write-Warning "No bot token or chat id in the app database. Save them in Risk Settings."
        return
    }
    $body = @{ chat_id = $ChatId; text = $Text } | ConvertTo-Json
    try {
        Invoke-RestMethod -Method Post -Uri "https://api.telegram.org/bot$Token/sendMessage" -ContentType "application/json; charset=utf-8" -Body $body | Out-Null
    } catch {
        Write-Warning "Telegram send failed. Check the bot token and chat id saved in the app."
    }
}

$up = Test-CopierUp
$previous = "up"
if (Test-Path $stateFile) {
    $previous = (Get-Content -LiteralPath $stateFile -Raw).Trim()
}
if ($up) {
    if ($previous -eq "down") {
        $token, $chat = Read-AlertTarget
        Send-Bot $token $chat "🟢 Copier process is running again`nSomething is listening on port $Port."
    }
    Set-Content -LiteralPath $stateFile -Value "up" -Encoding ascii
} else {
    if ($previous -ne "down") {
        $token, $chat = Read-AlertTarget
        Send-Bot $token $chat "🔴 Copier process is not running`nNothing is listening on port $Port. The app or the Windows session may be down."
    }
    Set-Content -LiteralPath $stateFile -Value "down" -Encoding ascii
}
