param(
    [ValidateSet('All', 'Backend', 'Frontend')]
    [string]$Scope = 'All'
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Invoke-Check {
    param([string]$Command, [string[]]$Arguments)
    Write-Host "> $Command $($Arguments -join ' ')"
    & $Command @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Check failed (exit $LASTEXITCODE): $Command $($Arguments -join ' ')"
    }
}

Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    Invoke-Check 'git' @('diff', '--check')
    Invoke-Check 'git' @('diff', '--cached', '--check')
    if ($Scope -in @('All', 'Backend')) {
        if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
            throw 'Install uv, then run: uv sync --frozen'
        }
        Invoke-Check 'uv' @('run', '--frozen', 'python', '-m', 'pytest', '-q')
    }
    if ($Scope -in @('All', 'Frontend')) {
        if (-not (Test-Path 'web/node_modules')) {
            throw 'Install frontend dependencies first: npm --prefix web ci --ignore-scripts'
        }
        $npmCommand = if ($env:OS -eq 'Windows_NT') { 'npm.cmd' } else { 'npm' }
        Push-Location 'web'
        try {
            Invoke-Check $npmCommand @('run', 'typecheck')
            Invoke-Check $npmCommand @('test')
            # The project's build script also runs a deployment migrator.
            # A local check must not apply migrations to a configured database.
            $databaseUrl = [Environment]::GetEnvironmentVariable('DATABASE_URL', 'Process')
            try {
                [Environment]::SetEnvironmentVariable('DATABASE_URL', $null, 'Process')
                Invoke-Check $npmCommand @('run', 'build')
            } finally {
                [Environment]::SetEnvironmentVariable('DATABASE_URL', $databaseUrl, 'Process')
            }
        } finally {
            Pop-Location
        }
    }
    Write-Host "PASS: $Scope checks. Review your diff before committing."
} finally {
    Pop-Location
}
