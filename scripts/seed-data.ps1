[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('development', 'test')]
    [string]$Environment
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Push-Location -LiteralPath (Join-Path $projectRoot 'backend')
try {
    & '.\.venv\Scripts\python.exe' -m app.db.seed --environment $Environment
    if ($LASTEXITCODE -ne 0) { throw 'Reference seeding failed; no account credentials were created.' }
} finally { Pop-Location }
