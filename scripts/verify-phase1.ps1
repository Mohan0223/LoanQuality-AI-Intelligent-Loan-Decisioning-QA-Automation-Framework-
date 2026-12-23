Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$verificationCache = Join-Path $projectRoot ('.local\pytest-cache\' + [System.Environment]::UserName)
# Agent and interactive Windows users must not contend over each other's cache ACLs.
$backendCache = 'cache_dir=' + (Join-Path $verificationCache 'backend')
$qaCache = 'cache_dir=' + (Join-Path $verificationCache 'qa')
$temporaryPath = [System.IO.Path]::GetFullPath((Join-Path $projectRoot ('.local\test-temp\' + [System.Environment]::UserName + '\' + [guid]::NewGuid().ToString('N'))))
if (-not $temporaryPath.StartsWith($projectRoot + '\', [System.StringComparison]::OrdinalIgnoreCase)) { throw 'Test temporary path escaped the workspace.' }
New-Item -ItemType Directory -Path (Split-Path $temporaryPath -Parent) -Force | Out-Null
$temporaryArgument = '--basetemp=' + $temporaryPath

Push-Location -LiteralPath (Join-Path $projectRoot 'backend')
try {
    foreach ($arguments in @(
        @('-m', 'pip', 'check'),
        @('-m', 'ruff', 'check', '.'),
        @('-m', 'ruff', 'format', '--check', '.'),
        @('-m', 'mypy'),
        @('-m', 'pytest', '-o', $backendCache, $temporaryArgument, '--html=reports/phase1.html', '--self-contained-html', '--junitxml=reports/junit.xml')
    )) {
        & '.\.venv\Scripts\python.exe' @arguments
        if ($LASTEXITCODE -ne 0) { throw "Backend check failed: $($arguments -join ' ')" }
    }
} finally { Pop-Location }

Push-Location -LiteralPath (Join-Path $projectRoot 'frontend')
try {
    & npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw 'Frontend type check/build failed.' }
} finally { Pop-Location }

Push-Location -LiteralPath (Join-Path $projectRoot 'qa')
try {
    & '.\.venv\Scripts\python.exe' -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'QA dependency check failed.' }
    & '.\.venv\Scripts\python.exe' -m pytest tests/smoke -o $qaCache --html=reports/phase1.html --self-contained-html --junitxml=reports/junit.xml
    if ($LASTEXITCODE -ne 0) { throw 'Independent smoke checks failed. Keep database/backend/frontend running and verify the selected browser is installed.' }
} finally { Pop-Location }

Write-Output 'Phase 1 local checks passed. This does not verify future loan/authentication features.'
