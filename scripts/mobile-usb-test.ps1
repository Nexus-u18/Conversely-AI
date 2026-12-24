# Connect both test phones, or run once per phone with -Role assisted / regular.
# Test tokens are never printed or included in HTTP requests to Metro.
[CmdletBinding()]
param(
  [ValidateSet('assisted', 'regular')][string]$Role,
  [string]$Serial
)
$ErrorActionPreference = 'Stop'
$adbCmd = (Get-Command adb -ErrorAction SilentlyContinue).Source
if (-not $adbCmd) {
  $adbCmd = Get-Item "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Google.PlatformTools*\platform-tools\adb.exe" -ErrorAction SilentlyContinue |
    Select-Object -First 1 -ExpandProperty FullName
}
if (-not $adbCmd) { throw 'Install Android platform tools with winget install --id Google.PlatformTools --exact' }

$phones = @(& $adbCmd devices | ForEach-Object { if ($_ -match '^(\S+)\s+device\s*$') { $Matches[1] } })
if ($Serial) { $phones = @($phones | Where-Object { $_ -eq $Serial }) }
if ($Role) { $roles = @($Role) } else { $roles = @('assisted','regular') }
if ($phones.Count -ne $roles.Count) {
  throw 'Connect and authorize two phones, or use -Role assisted or -Role regular for one phone. Use -Serial to select a specific device.'
}
$sessions = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot '..\backend\local_test_sessions.json') | ConvertFrom-Json
for ($i = 0; $i -lt $phones.Count; $i++) {
  $device = $phones[$i]
  $side = $roles[$i]
  $account = $sessions.accounts.$side
  if (-not $account.accessToken -or -not $account.id) { throw 'Missing local test session.' }
  foreach ($port in 8000,8081) {
    & $adbCmd -s $device reverse "tcp:$port" "tcp:$port" | Out-Null
    if ($LASTEXITCODE) { throw "USB forwarding failed on port $port." }
  }
  # Use stdin, keep the fragment out of the desktop process command line and
  # suppress Android's intent echo. Use only trusted development devices.
  $token = [uri]::EscapeDataString($account.accessToken)
  $uid = [uri]::EscapeDataString($account.id)
  $url = "http://localhost:8081/#devToken=$token&devUserId=$uid"
  "am start -a android.intent.action.VIEW -d '$url' -p com.android.chrome >/dev/null 2>&1" |
    & $adbCmd -s $device shell -T 2>$null | Out-Null
  if ($LASTEXITCODE) { throw "Could not start Chrome for $side." }
  Write-Host "Forwarded ports 8000 and 8081 and requested Chrome for $side ($($account.displayName))."
}
