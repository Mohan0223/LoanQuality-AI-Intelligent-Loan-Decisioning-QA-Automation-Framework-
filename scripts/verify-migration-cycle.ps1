[CmdletBinding()]
param([switch]$AllowTestSchemaReset)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if (-not $AllowTestSchemaReset) {
    throw 'This removes isolated test schema/reference data. Use -AllowTestSchemaReset only after reviewing the Phase 2 guide.'
}
$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Push-Location -LiteralPath (Join-Path $projectRoot 'backend')
try {
    & '.\.venv\Scripts\python.exe' -m app.db.verify_cycle --allow-test-schema-reset
    if ($LASTEXITCODE -ne 0) { throw 'Test-only migration rehearsal failed; inspect errors before retrying.' }
} finally { Pop-Location }
