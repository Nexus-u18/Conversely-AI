# Conversely AI — USB Mobile Browser Test Helper (no APK build required!)
# Forwards ports 8000 (FastAPI) and 8081 (Expo Web) from your Android phone
# to this PC over USB so Android Chrome treats http://localhost:8081 as a
# Secure Context (enabling real microphone + WebRTC + LiveKit Cloud!).
#
# Tokens are read strictly from local gitignored backend/local_test_sessions.json
# and printed ONLY in your own local terminal — never exposed publicly.

$ErrorActionPreference = 'Stop'

# Locate adb
$adbCmd = (Get-Command adb -ErrorAction SilentlyContinue).Source
if (-not $adbCmd) {
  $adbCmd = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Recurse -Filter 'adb.exe' -ErrorAction SilentlyContinue |
    Select-Object -First 1 -ExpandProperty FullName
}
if (-not $adbCmd) {
  Write-Error "adb.exe not found. Run: winget install --id Google.PlatformTools --exact"
  exit 1
}

Write-Host "Checking connected Android devices..." -ForegroundColor Cyan
$devicesOutput = & $adbCmd devices
$devicesOutput

$connectedLines = $devicesOutput | Select-String '\tdevice$'
if (-not $connectedLines) {
  Write-Warning "No authorized Android device detected yet."
  Write-Host "On your phone: enable Developer options -> USB debugging, plug in via USB, and tap Allow on the RSA prompt." -ForegroundColor Yellow
  Write-Host "Then re-run this script: .\scripts\mobile-usb-test.ps1" -ForegroundColor Yellow
  exit 1
}

Write-Host "`nConfiguring USB port forwarding (localhost:8000 & localhost:8081)..." -ForegroundColor Cyan
& $adbCmd reverse tcp:8000 tcp:8000
if ($LASTEXITCODE -ne 0) { Write-Error "Failed to forward port 8000."; exit 1 }
& $adbCmd reverse tcp:8081 tcp:8081
if ($LASTEXITCODE -ne 0) { Write-Error "Failed to forward port 8081."; exit 1 }
& $adbCmd reverse --list

$sessPath = Join-Path $PSScriptRoot '..\backend\local_test_sessions.json'
if (-not (Test-Path $sessPath)) {
  Write-Warning "Local test sessions not found. Run: python backend/scripts/seed_local_test.py"
  exit 1
}

$data = Get-Content $sessPath | ConvertFrom-Json
$a = $data.accounts.assisted
$r = $data.accounts.regular

Write-Host "`n=== PRIVATE LOCAL TEST URLS (DO NOT SHARE PUBLICLY) ===" -ForegroundColor Green
Write-Host "ASSISTED USER ($($a.displayName) / $($a.phoneNumber) — Laptop OR Phone):" -ForegroundColor Yellow
Write-Host "  http://localhost:8081/?devToken=$($a.accessToken)&devUserId=$($a.id)"
Write-Host "`nREGULAR USER ($($r.displayName) / $($r.phoneNumber) — Other Phone OR Laptop Incognito):" -ForegroundColor Yellow
Write-Host "  http://localhost:8081/?devToken=$($r.accessToken)&devUserId=$($r.id)"
Write-Host "`nTip: Pipe to Set-Clipboard, or open chrome://inspect on desktop Chrome to push the URL straight to your USB-connected phone!" -ForegroundColor Cyan
