<#
 Run Resolv on real test accounts (staging): Supabase, Google, Turnstile, Shopify, Stripe test mode, SMTP.

   .\scripts\staging.ps1 -Init      create .env.staging (git-ignored) with its random values filled in
   .\scripts\staging.ps1 -Check     check every account by name only, then stop
   .\scripts\staging.ps1            check, then start the app on 127.0.0.1:8000 in its own window
   .\scripts\staging.ps1 -Tunnel    also start cloudflared (a named tunnel if STAGING_TUNNEL is set)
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

uv run python scripts/staging.py check
$checked = $LASTEXITCODE
if ($Check) { exit $checked }
if ($checked -ne 0) { throw "staging is not ready (see the fail lines above)" }
if (Test-Path $pidFile) { throw "Already started (see .staging-pids). Run .\scripts\staging.ps1 -Stop first." }

Start-Window "app" "uv run python scripts/staging.py serve"

if ($Tunnel) {
    if (-not (Get-Command cloudflared -ErrorAction SilentlyContinue)) {
        Write-Warning "cloudflared is not installed: winget install --id Cloudflare.cloudflared"
    } else {
        $named = (Select-String -Path ".env.staging" -Pattern "^STAGING_TUNNEL=(\S+)" | Select-Object -First 1)
        if ($named) {
            Start-Window "tunnel" "cloudflared tunnel run $($named.Matches[0].Groups[1].Value)"
        } else {
            Start-Window "tunnel" "cloudflared tunnel --url http://127.0.0.1:8000"
            Write-Host "quick tunnel: copy the https://...trycloudflare.com address from its window into"
            Write-Host "PUBLIC_APP_URL in .env.staging, update the Google and Shopify redirect URLs, then -Stop and start again."
        }
    }
}

Write-Host ""
Write-Host "staging app : http://127.0.0.1:8000/login  (owners use PUBLIC_APP_URL)"
Write-Host "log         : logs\staging.log"
Write-Host "live checks : `$env:STAGING=1; uv run pytest tests/staging -v"
Write-Host "stop        : .\scripts\staging.ps1 -Stop"
