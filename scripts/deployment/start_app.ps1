# Starts PageProof without VS Code: database, small answer model, web page. Press Enter to stop and give the memory back.
#   start-pageproof.cmd                        (double-click)
#   start-pageproof.cmd -Light                 no answer model: dates, lists and search only
#   start-pageproof.cmd -Model gemma3-text:4b  better answers, needs much more memory
param([string]$Model = "granite4:1b-h", [switch]$Light)

$root = Resolve-Path "$PSScriptRoot\..\.."
Set-Location $root
$python = "$root\.venv312\Scripts\python.exe"
$app = "http://127.0.0.1:8000"

function Get-FreeGB {
    (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1MB
}

function Test-Docker {
    docker info *> $null
    return $LASTEXITCODE -eq 0
}

# 0. Another PageProof (or another program) on the same port? The page would open with the wrong key.
if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
    Write-Host "Port 8000 is already in use. Close the other PageProof window first." -ForegroundColor Red
    Read-Host "Press Enter to close"
    exit 1
}

# 1. Is there enough memory? If not, name the biggest programs.
$free = Get-FreeGB
Write-Host ("Free memory: {0:N1} GB" -f $free)
$need = 10                    # measured 26 Dec 2026 with the small model
if ($Light) { $need = 8 }
if ($free -lt $need + 2) {    # 2 GB for everything else
    Write-Host "PageProof needs about $need GB, so the laptop may freeze. Biggest programs (close what you do not need, or restart Windows):" -ForegroundColor Yellow
    Get-Process | Group-Object Name | ForEach-Object {
        $sum = ($_.Group | Measure-Object WorkingSet64 -Sum).Sum / 1GB
        [pscustomobject]@{ Program = $_.Name; GB = [math]::Round($sum, 1) }
    } | Sort-Object GB -Descending | Select-Object -First 5 | Format-Table -AutoSize | Out-Host
    Read-Host "Press Enter to go on"
}

# 2. The database (Docker). Remember whether this script started Docker, so that it only stops its own.
$startedDocker = $false
if (-not (Test-Docker)) {
    Write-Host "Starting Docker ..."
    Start-Process "$env:LOCALAPPDATA\Programs\DockerDesktop\Docker Desktop.exe"
    $startedDocker = $true
    $tries = 0
    while (-not (Test-Docker)) {
        $tries = $tries + 1
        if ($tries -gt 60) { Write-Host "Docker did not start." -ForegroundColor Red; Read-Host "Press Enter to close"; exit 1 }
        Start-Sleep 3
    }
}
docker compose up -d qdrant

# 3. The server, with your own RAGBOT_API_KEY if it is set, else a new access key each time. It only listens on this computer.
$key = $env:RAGBOT_API_KEY
if (-not $key) { $key = [guid]::NewGuid().ToString("N") }
$env:RAGBOT_API_KEY = $key
$env:RAGBOT_LLM_MODEL = $Model
$env:RAGBOT_USE_LLM = "true"
if ($Light) { $env:RAGBOT_USE_LLM = "false" }
$server = Start-Process $python -ArgumentList "-m uvicorn src.api.main:app --host 127.0.0.1 --port 8000" -PassThru -WindowStyle Hidden `
    -RedirectStandardError "$root\data\logs\server.log" -RedirectStandardOutput "$root\data\logs\server_requests.log"

# 4. Open the page when the models are loaded.
Write-Host "Loading the models, about a minute ..."
$ready = $false
for ($i = 0; $i -lt 90 -and -not $ready -and -not $server.HasExited; $i++) {
    Start-Sleep 2
    try { $ready = (Invoke-RestMethod "$app/health").models_loaded } catch { }
}
if ($ready) {
    Write-Host ("Ready. Free memory: {0:N1} GB" -f (Get-FreeGB)) -ForegroundColor Green
    Start-Process "$app/app/#key=$key"
} else {
    Write-Host "PageProof did not start. See data\logs\server.log" -ForegroundColor Red
}

# 5. Stop everything again.
Read-Host "Press Enter to stop PageProof"
taskkill /PID $server.Id /T /F *> $null
if (-not $Light) { ollama stop $Model }
docker compose stop qdrant
if ($startedDocker) { docker desktop stop }
Write-Host ("Stopped. Free memory: {0:N1} GB" -f (Get-FreeGB))
