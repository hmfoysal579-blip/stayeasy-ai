$State = Join-Path $PSScriptRoot ".state.json"

if (-not (Test-Path $State)) {
    Write-Host "No preview running." -ForegroundColor Yellow
    exit 0
}

$s = Get-Content $State -Raw | ConvertFrom-Json
Write-Host "Preview started: $($s.started_at)"
Write-Host ""

foreach ($pair in @(
    @{ name = "backend";  pid = $s.backend_pid;  port = 8000 },
    @{ name = "frontend"; pid = $s.frontend_pid; port = 5173 },
    @{ name = "tunnel";   pid = $s.tunnel_pid;   port = $null }
)) {
    $alive = Get-Process -Id $pair.pid -ErrorAction SilentlyContinue
    $status = if ($alive) { "RUNNING" } else { "STOPPED" }
    $color  = if ($alive) { "Green" } else { "Red" }
    Write-Host ("  {0,-10} pid={1,-6} {2}" -f $pair.name, $pair.pid, $status) -ForegroundColor $color
}

Write-Host ""
Write-Host "Public URL: $($s.tunnel_url)" -ForegroundColor Cyan

foreach ($p in 8000, 5173) {
    $inUse = Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue
    Write-Host ("Port {0}: {1}" -f $p, $(if ($inUse) { "in use" } else { "free" }))
}
