<#
 Run Resolv on real test accounts (staging): Supabase, Google, Stripe test mode, SMTP.

   .\scripts\staging.ps1 -Init      create .env.staging (git-ignored) with its random values filled in
   .\scripts\staging.ps1 -Check     check every account by name only, then stop
   .\scripts\staging.ps1            check, then start the app on 127.0.0.1:8000 and its worker, each in its own window
   .\scripts\staging.ps1 -Tunnel    start cloudflared first: a quick tunnel's new address is written to
                                    PUBLIC_APP_URL and the URLs to register are printed
                                    (a named tunnel if STAGING_TUNNEL is set)
   .\scripts\staging.ps1 -Stop      stop only what this script started

 Setup for each account: docs\setup\staging-real-accounts.md. Process ids are kept in
 .staging-pids so -Stop never touches anything else.
#>
param([switch]$Init, [switch]$Check, [switch]$Tunnel, [switch]$Stop)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$pidFile = Join-Path $root ".staging-pids"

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

function Start-Window($name, $command) {
    $p = Start-Process powershell -PassThru -WorkingDirectory $root `
        -ArgumentList "-NoExit", "-Command", "`$Host.UI.RawUI.WindowTitle='resolv staging $name'; $command"
    Add-Content $pidFile "$name=$($p.Id)"
}

if ($Stop) { Stop-Started; return }
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw "uv is not installed (https://docs.astral.sh/uv/)" }
if ($Init) { uv run python scripts/staging.py init; return }
if (-not (Test-Path ".env")) { throw ".env not found. Copy .env.example to .env and fill it in." }
if (-not (Test-Path ".env.staging")) { throw ".env.staging not found. Run .\scripts\staging.ps1 -Init first." }

if ($Tunnel -and -not $Check) {
    if (Test-Path $pidFile) { throw "Already started (see .staging-pids). Run .\scripts\staging.ps1 -Stop first." }
    if (-not (Get-Command cloudflared -ErrorAction SilentlyContinue)) {
        throw "cloudflared is not installed: winget install --id Cloudflare.cloudflared"
    }
    $named = (Select-String -Path ".env.staging" -Pattern "^STAGING_TUNNEL=(\S+)" | Select-Object -First 1)
    if ($named) {
        Start-Window "tunnel" "cloudflared tunnel run $($named.Matches[0].Groups[1].Value)"
    } else {
        New-Item -ItemType Directory -Force "logs" | Out-Null
        $tunnelLog = Join-Path $root "logs\tunnel.log"
        if (Test-Path $tunnelLog) { Remove-Item $tunnelLog }
        Start-Window "tunnel" "cloudflared tunnel --url http://127.0.0.1:8000 --logfile '$tunnelLog'"
        Write-Host "waiting for the quick tunnel address..."
        $address = ""
        for ($i = 0; $i -lt 60 -and -not $address; $i++) {
            Start-Sleep -Seconds 1
            if (Test-Path $tunnelLog) {
                $hit = Select-String -Path $tunnelLog -Pattern 'https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com' |
                    Select-Object -Last 1
                if ($hit) { $address = $hit.Matches[0].Value }
            }
        }
        if (-not $address) { Stop-Started; throw "no tunnel address after 60 seconds (see the tunnel window)" }
        uv run python scripts/staging.py set-url $address
        Write-Host "Paste that into Google now; the app starts in the meantime."
    }
}

uv run python scripts/staging.py check
$checked = $LASTEXITCODE
if ($Check) { exit $checked }
if ($checked -ne 0) { Stop-Started; throw "staging is not ready (see the fail lines above)" }
if ((Test-Path $pidFile) -and -not $Tunnel) { throw "Already started (see .staging-pids). Run .\scripts\staging.ps1 -Stop first." }

Start-Window "app" "uv run python scripts/staging.py serve"
Start-Window "worker" "uv run python scripts/staging.py worker"

Write-Host ""
$public = (Select-String -Path ".env.staging" -Pattern "^PUBLIC_APP_URL=(\S+)" | Select-Object -First 1)
if ($public) { $public = $public.Matches[0].Groups[1].Value } else { $public = "(PUBLIC_APP_URL is empty)" }
Write-Host "open        : $public/signup   (use this https address: staging cookies are https-only)"
Write-Host "log         : logs\staging.log"
Write-Host "live checks : `$env:STAGING=1; uv run pytest tests/staging -v"
Write-Host "stop        : .\scripts\staging.ps1 -Stop"
