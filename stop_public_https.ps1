$ErrorActionPreference = "SilentlyContinue"
$AppDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PidDir = Join-Path $AppDir ".run/pids"

$pidFiles = @(
  Join-Path $PidDir "cloudflared.pid",
  Join-Path $PidDir "uvicorn.pid"
)

foreach ($file in $pidFiles) {
  if (Test-Path $file) {
    $pidValue = Get-Content $file | Select-Object -First 1
    if ($pidValue) {
      Stop-Process -Id ([int]$pidValue) -Force
    }
    Remove-Item $file -Force
  }
}

Get-Process -Name cloudflared -ErrorAction SilentlyContinue | Stop-Process -Force
Get-CimInstance Win32_Process | Where-Object {
  $_.Name -match "^python(\.exe)?$" -and $_.CommandLine -match "uvicorn api_server:app"
} | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }

Write-Host "Public HTTPS processes dihentikan."
