$ErrorActionPreference = "Continue"
$State = Join-Path $PSScriptRoot ".state.json"

if (-not (Test-Path $State)) {
    Write-Host "No preview state file — nothing running."
    exit 0
}

$s = Get-Content $State -Raw | ConvertFrom-Json
Write-Host "Stopping preview processes ..."

foreach ($name in "tunnel_pid","frontend_pid","backend_pid") {
    $procId = $s.$name
    if ($procId) {
        taskkill /PID $procId /T /F 2>&1 | Out-Null
        Write-Host "  killed $name ($procId)"
    }
}

Start-Sleep -Seconds 2

$stillUsed = Get-NetTCPConnection -LocalPort 8000,5173 -State Listen -ErrorAction SilentlyContinue
if ($stillUsed) {
    Write-Host "WARNING: ports still in use:" -ForegroundColor Yellow
    $stillUsed | Select-Object LocalPort, OwningProcess | Format-Table -AutoSize
} else {
    Write-Host "Ports 8000 and 5173 are free." -ForegroundColor Green
}

Remove-Item $State -Force
Write-Host "Stopped."

