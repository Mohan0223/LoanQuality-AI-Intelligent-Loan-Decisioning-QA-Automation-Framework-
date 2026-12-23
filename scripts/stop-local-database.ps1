[CmdletBinding()]
param([string]$PostgresBin = 'C:\Program Files\PostgreSQL\18\bin')
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$clusterPath = Join-Path $projectRoot '.local\postgres-data'
if (-not (Test-Path -LiteralPath (Join-Path $clusterPath 'PG_VERSION'))) {
    throw 'No project-local PostgreSQL cluster found.'
}
& (Join-Path $PostgresBin 'pg_ctl.exe') stop -D $clusterPath -m fast -w
if ($LASTEXITCODE -ne 0) { throw 'Could not stop the project-local database. Read the preceding output.' }
