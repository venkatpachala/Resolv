<#
 Run the whole test suite on PostgreSQL (the database production uses).

   .\scripts\test-postgres.ps1            start the test database, run every test, stop it
   .\scripts\test-postgres.ps1 -Keep      leave the database running afterwards
   .\scripts\test-postgres.ps1 tests/api  pass any pytest arguments after the switches

 Needs Docker Desktop running. The database lives in memory (tmpfs) on port 55432 and is
 wiped every time, so it never touches your dev data.
#>
param([switch]$Keep, [Parameter(ValueFromRemainingArguments = $true)][string[]]$PytestArgs)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

docker info *> $null
if ($LASTEXITCODE -ne 0) { throw "Docker is not running. Open Docker Desktop and wait until it says 'running'." }

# docker-compose.yml also defines the api service, which insists on these two variables
# even though the test database never uses them. Placeholders, only while compose runs.
function Invoke-Compose {
    $set = @()
    foreach ($name in "OPS_PASSWORD", "OPS_SESSION_SECRET") {
        if (-not (Test-Path "Env:$name")) { Set-Item "Env:$name" "unused-by-the-test-database"; $set += $name }
    }
    try { docker compose --profile test @args } finally { foreach ($name in $set) { Remove-Item "Env:$name" } }
}

Write-Host "starting the test database (pgvector/pgvector:pg16 on port 55432)..."
Invoke-Compose up -d --wait postgres-test
if ($LASTEXITCODE -ne 0) { throw "could not start postgres-test" }

$env:TEST_DATABASE_URL = "postgresql+psycopg2://d2c:d2c@127.0.0.1:55432/d2c_test"
try {
    Write-Host "running the suite on PostgreSQL..."
    if (-not $PytestArgs) { $PytestArgs = @() }
    uv run --frozen python -m pytest -q -p no:cacheprovider @PytestArgs
    $code = $LASTEXITCODE
} finally {
    Remove-Item Env:TEST_DATABASE_URL -ErrorAction SilentlyContinue
    if (-not $Keep) {
        Invoke-Compose rm -sfv postgres-test | Out-Null
        Write-Host "test database removed"
    }
}
exit $code
