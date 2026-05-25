param(
  [int]$Port = 8000
)

$ErrorActionPreference = "Stop"
$AppDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RunDir = Join-Path $AppDir ".run"
$LogDir = Join-Path $RunDir "logs"
$PidDir = Join-Path $RunDir "pids"

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
New-Item -ItemType Directory -Force -Path $PidDir | Out-Null

$UvicornOut = Join-Path $LogDir "uvicorn.out.log"
$UvicornErr = Join-Path $LogDir "uvicorn.err.log"
$TunnelOut = Join-Path $LogDir "tunnel.out.log"
$TunnelErr = Join-Path $LogDir "tunnel.err.log"

$cloudflaredCmd = Get-Command cloudflared -ErrorAction SilentlyContinue
$cloudflaredPath = if ($cloudflaredCmd) { $cloudflaredCmd.Source } else { "C:\Program Files (x86)\cloudflared\cloudflared.exe" }
if (-not (Test-Path $cloudflaredPath)) {
  throw "cloudflared belum terpasang. Install dulu: winget install Cloudflare.cloudflared"
}

Get-Process -Name cloudflared -ErrorAction SilentlyContinue | Stop-Process -Force

$existingPython = Get-CimInstance Win32_Process | Where-Object {
  $_.Name -match "^python(\.exe)?$" -and $_.CommandLine -match "uvicorn api_server:app"
}
foreach ($p in $existingPython) {
  Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
}

$uvicornArgs = @("-m", "uvicorn", "api_server:app", "--host", "0.0.0.0", "--port", "$Port")
$uvicornProc = Start-Process -FilePath "python" -ArgumentList $uvicornArgs -WorkingDirectory $AppDir -RedirectStandardOutput $UvicornOut -RedirectStandardError $UvicornErr -WindowStyle Hidden -PassThru
$uvicornProc.Id | Set-Content -Encoding ascii (Join-Path $PidDir "uvicorn.pid")

Start-Sleep -Seconds 2

$tunnelArgs = @("tunnel", "--url", "http://127.0.0.1:$Port")
$tunnelProc = Start-Process -FilePath $cloudflaredPath -ArgumentList $tunnelArgs -WorkingDirectory $AppDir -RedirectStandardOutput $TunnelOut -RedirectStandardError $TunnelErr -WindowStyle Hidden -PassThru
$tunnelProc.Id | Set-Content -Encoding ascii (Join-Path $PidDir "cloudflared.pid")

$deadline = (Get-Date).AddSeconds(30)
$publicUrl = ""
while ((Get-Date) -lt $deadline) {
  if (Test-Path $TunnelErr) {
    $match = Select-String -Path $TunnelErr -Pattern "https://[a-zA-Z0-9-]+\.trycloudflare\.com" -AllMatches -ErrorAction SilentlyContinue | Select-Object -Last 1
    if ($match -and $match.Matches.Count -gt 0) {
      $publicUrl = $match.Matches[$match.Matches.Count - 1].Value
      break
    }
  }
  Start-Sleep -Milliseconds 600
}

if (-not $publicUrl) {
  Write-Output "Tunnel aktif, tapi URL belum terbaca. Cek log: $TunnelErr"
  exit 1
}

Write-Output "PUBLIC_URL=$publicUrl"
Write-Output "Uvicorn PID=$($uvicornProc.Id)"
Write-Output "Cloudflared PID=$($tunnelProc.Id)"
Write-Output "Gunakan URL ini sebagai baseUrl App Inventor."
