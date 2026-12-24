[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('development', 'test', 'production')]
    [string]$Environment,
    [ValidateSet('upgrade', 'current', 'check', 'history')]
    [string]$Action = 'upgrade'
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Push-Location -LiteralPath (Join-Path $projectRoot 'backend')
try {
    $migrationArguments = @('-m', 'alembic', '-x', "environment=$Environment", $Action)
    if ($Action -eq 'upgrade') { $migrationArguments += 'head' }
    & '.\.venv\Scripts\python.exe' @migrationArguments
    if ($LASTEXITCODE -ne 0) { throw "Database $Action failed; inspect the first error, preserving existing data." }
} finally { Pop-Location }
