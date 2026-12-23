Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Push-Location -LiteralPath (Join-Path $projectRoot 'backend')
try {
    & '.\.venv\Scripts\python.exe' -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers
    if ($LASTEXITCODE -ne 0) { throw 'Backend stopped with an error. Read the preceding log.' }
} finally { Pop-Location }
