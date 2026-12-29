<#
 One command to run Resolv locally.

   .\scripts\dev.ps1            start API + worker (seeds a test brand first)
   .\scripts\dev.ps1 -Web       also start the web app (needs: npm --prefix web install)
   .\scripts\dev.ps1 -NoSeed    skip creating the test brand
   .\scripts\dev.ps1 -Stop      stop only what this script started

 Each service opens in its own window so you can read its log. Process ids are kept in
 .dev-pids so -Stop never touches anything else.
#>
param([switch]$Web, [switch]$NoSeed, [switch]$Stop)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$pidFile = Join-Path $root ".dev-pids"

function Stop-Started {
    if (-not (Test-Path $pidFile)) { Write-Host "nothing to stop"; return }
    foreach ($line in Get-Content $pidFile) {
        $name, $id = $line -split "="
        if (Get-Process -Id $id -ErrorAction SilentlyContinue) {
            taskkill /T /F /PID $id | Out-Null
            Write-Host "stopped $name (pid $id)"
        } else {
            Write-Host "$name (pid $id) was already gone"
        }
    }
    Remove-Item $pidFile
}

if ($Stop) { Stop-Started; return }

if (-not (Test-Path ".env")) { throw ".env not found. Copy .env.example to .env and fill it in." }
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw "uv is not installed (https://docs.astral.sh/uv/)" }
if (Test-Path $pidFile) { throw "Already started (see .dev-pids). Run .\scripts\dev.ps1 -Stop first." }

$envText = Get-Content ".env" -Raw
foreach ($name in "OPS_SESSION_SECRET", "OPENAI_API_KEY") {
    if ($envText -notmatch "(?m)^$name=\S") { Write-Warning "$name is empty in .env" }
}
if ($envText -notmatch "(?m)^OPS_PASSWORD=\S") { Write-Warning "OPS_PASSWORD is empty in .env: the ops login will not work" }

if (-not $NoSeed) {
    Write-Host "seeding the test brand..."
    uv run --env-file .env python scripts/seed_pilot.py
    if ($LASTEXITCODE -ne 0) { throw "seeding failed" }
}

# Both services append their JSON log lines here, so one chat message can be followed:
#   uv run python -m observability.trace
$env:LOG_FILE = Join-Path $root "logs\dev.log"

function Start-Service-Window($name, $command) {
    $p = Start-Process powershell -PassThru -WorkingDirectory $root `
        -ArgumentList "-NoExit", "-Command", "`$Host.UI.RawUI.WindowTitle='resolv $name'; $command"
    Add-Content $pidFile "$name=$($p.Id)"
}

Start-Service-Window "api" "uv run --env-file .env uvicorn gateway.main:app --host 127.0.0.1 --port 8000 --reload"
Start-Service-Window "worker" "uv run --env-file .env python -m controlplane.worker"
if ($Web) { Start-Service-Window "web" "npm --prefix web run dev" }

Write-Host "waiting for the API..."
$ready = $false
for ($i = 0; $i -lt 40 -and -not $ready; $i++) {
    Start-Sleep -Seconds 1
    try { $ready = (Invoke-WebRequest "http://127.0.0.1:8000/health" -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200 } catch {}
}
if (-not $ready) { Write-Warning "API did not answer /health in 40s. Check the 'resolv api' window." }

Write-Host ""
Write-Host "API      http://127.0.0.1:8000        (ready check: /ready)"
Write-Host "Console  http://127.0.0.1:8000/login  (pilot@example.com / resolv-dev-pass, or Start free)"
if ($Web) { Write-Host "Web app  http://127.0.0.1:8080" }
Write-Host "Stop     .\scripts\dev.ps1 -Stop"
