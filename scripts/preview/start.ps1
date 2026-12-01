$ErrorActionPreference = "Stop"
$Root     = Resolve-Path "$PSScriptRoot\..\.."
$Frontend = Join-Path $Root "frontend"
$Logs     = Join-Path $PSScriptRoot "logs"
$State    = Join-Path $PSScriptRoot ".state.json"

Write-Host ""
Write-Host "=== StayEasy.ai preview start ===" -ForegroundColor Cyan

# 1. Tool checks
$cloudflaredExe = $null
$cmd = Get-Command cloudflared -ErrorAction SilentlyContinue
if ($cmd) { $cloudflaredExe = $cmd.Source }
if (-not $cloudflaredExe) {
    foreach ($candidate in @(
        "C:\Program Files\cloudflared\cloudflared.exe",
        "C:\Program Files (x86)\cloudflared\cloudflared.exe"
    )) {
        if (Test-Path $candidate) {
            $cloudflaredExe = $candidate
            $env:PATH = "$(Split-Path $candidate -Parent);$env:PATH"
            break
        }
    }
}
if (-not $cloudflaredExe) {
    Write-Host "ERROR: cloudflared not installed." -ForegroundColor Red
    Write-Host "Install with:  winget install --id Cloudflare.cloudflared --source winget"
    exit 1
}
if (-not (Get-Command python -ErrorAction SilentlyContinue)) { Write-Host "ERROR: python not on PATH"; exit 1 }
if (-not (Get-Command npm -ErrorAction SilentlyContinue))    { Write-Host "ERROR: npm not on PATH";    exit 1 }
if (-not (Test-Path (Join-Path $Frontend "node_modules"))) {
    Write-Host "ERROR: frontend/node_modules missing. Run:  cd `"$Frontend`"; npm install"
    exit 1
}

# 2. Refuse duplicates
if (Test-Path $State) {
    Write-Host "State file already exists at $State" -ForegroundColor Yellow
    Write-Host "Run .\status.ps1 to inspect, or .\stop.ps1 to clean up first."
    exit 1
}

# 3. Ports free?
foreach ($p in 8000, 5173) {
    if (Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue) {
        Write-Host "ERROR: port $p already in use" -ForegroundColor Red
        exit 1
    }
}

New-Item -ItemType Directory -Path $Logs -Force | Out-Null

# 4. Start backend
Write-Host "Starting backend on 127.0.0.1:8000 ..."
$backend = Start-Process -FilePath "python" `
    -ArgumentList "-m","uvicorn","backend.app.main:app","--host","127.0.0.1","--port","8000" `
    -WorkingDirectory $Root -PassThru -WindowStyle Hidden `
    -RedirectStandardOutput "$Logs\backend.out" -RedirectStandardError "$Logs\backend.err"

$deadline = (Get-Date).AddSeconds(30)
$backendUp = $false
while ((Get-Date) -lt $deadline) {
    $listen = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
    if ($listen) { $backendUp = $true; break }
    Start-Sleep -Milliseconds 300
}
if (-not $backendUp) {
    Write-Host "ERROR: backend did not start listening. See $Logs\backend.err" -ForegroundColor Red
    Get-Content "$Logs\backend.err" -ErrorAction SilentlyContinue | Select-Object -Last 20
    taskkill /PID $backend.Id /T /F 2>&1 | Out-Null
    exit 1
}
# Best-effort HTTP probe (warning only)
try {
    $r = Invoke-WebRequest "http://127.0.0.1:8000/health" -UseBasicParsing -TimeoutSec 2
    if ($r.StatusCode -eq 200) { Write-Host "Backend OK (health 200)" -ForegroundColor Green }
    else { Write-Host "Backend listening (health $($r.StatusCode))" -ForegroundColor Yellow }
} catch {
    Write-Host "Backend listening (health probe skipped)" -ForegroundColor Yellow
}

# 5. Start frontend
Write-Host "Starting frontend on 127.0.0.1:5173 ..."
$frontend = Start-Process -FilePath "cmd.exe" -ArgumentList "/c","npm run dev" `
    -WorkingDirectory $Frontend -PassThru -WindowStyle Hidden `
    -RedirectStandardOutput "$Logs\frontend.out" -RedirectStandardError "$Logs\frontend.err"

$deadline = (Get-Date).AddSeconds(40)
$frontUp = $false
while ((Get-Date) -lt $deadline) {
    $listen = Get-NetTCPConnection -LocalPort 5173 -State Listen -ErrorAction SilentlyContinue
    if ($listen) { $frontUp = $true; break }
    Start-Sleep -Milliseconds 300
}
if (-not $frontUp) {
    Write-Host "ERROR: frontend did not start listening. See $Logs\frontend.err" -ForegroundColor Red
    Get-Content "$Logs\frontend.out" -ErrorAction SilentlyContinue | Select-Object -Last 20
    Get-Content "$Logs\frontend.err" -ErrorAction SilentlyContinue | Select-Object -Last 20
    taskkill /PID $frontend.Id /T /F 2>&1 | Out-Null
    taskkill /PID $backend.Id  /T /F 2>&1 | Out-Null
    exit 1
}
Write-Host "Frontend OK (listening on 5173)" -ForegroundColor Green

# 6. Start tunnel
Write-Host "Starting Cloudflare Quick Tunnel ..."
$tunnel = Start-Process -FilePath $cloudflaredExe `
    -ArgumentList "tunnel","--url","http://127.0.0.1:5173" `
    -PassThru -WindowStyle Hidden `
    -RedirectStandardOutput "$Logs\cloudflared.out" -RedirectStandardError "$Logs\cloudflared.err"

$tunnelUrl = $null
$deadline = (Get-Date).AddSeconds(45)
while ((Get-Date) -lt $deadline) {
    foreach ($lf in @("$Logs\cloudflared.err","$Logs\cloudflared.out")) {
        if (Test-Path $lf) {
            try {
                $txt = Get-Content $lf -Raw -ErrorAction SilentlyContinue
            } catch { $txt = $null }
            if (-not [string]::IsNullOrWhiteSpace($txt)) {
                $m = [regex]::Match([string]$txt, 'https://[a-z0-9]+-[a-z0-9-]+\.trycloudflare\.com')
                if ($m.Success) { $tunnelUrl = $m.Value; break }
            }
        }
    }
    if ($tunnelUrl) { break }
    Start-Sleep -Milliseconds 500
}
if (-not $tunnelUrl) {
    Write-Host "ERROR: tunnel URL not detected. See $Logs\cloudflared.err" -ForegroundColor Red
    Get-Content "$Logs\cloudflared.err" -ErrorAction SilentlyContinue | Select-Object -Last 30
    taskkill /PID $tunnel.Id /T /F 2>&1 | Out-Null
    taskkill /PID $frontend.Id /T /F 2>&1 | Out-Null
    taskkill /PID $backend.Id  /T /F 2>&1 | Out-Null
    exit 1
}

# 7. Save state
@{
    started_at   = (Get-Date).ToUniversalTime().ToString("o")
    backend_pid  = $backend.Id
    frontend_pid = $frontend.Id
    tunnel_pid   = $tunnel.Id
    tunnel_url   = $tunnelUrl
} | ConvertTo-Json | Set-Content $State

Write-Host ""
Write-Host "================ PREVIEW READY ================" -ForegroundColor Green
Write-Host "  $tunnelUrl" -ForegroundColor Cyan
Write-Host "===============================================" -ForegroundColor Green
Write-Host ""
Write-Host "Use TEST DATA ONLY. Backend stays on 127.0.0.1." -ForegroundColor Yellow
Write-Host "Stop with: .\stop.ps1"