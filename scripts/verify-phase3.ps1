Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$cache = 'cache_dir=' + (Join-Path $projectRoot ('.local\pytest-cache\' + [System.Environment]::UserName + '\backend'))
$temporaryPath = [System.IO.Path]::GetFullPath((Join-Path $projectRoot ('.local\test-temp\' + [System.Environment]::UserName + '\' + [guid]::NewGuid().ToString('N'))))
if (-not $temporaryPath.StartsWith($projectRoot + '\', [System.StringComparison]::OrdinalIgnoreCase)) { throw 'Test temporary path escaped the workspace.' }
New-Item -ItemType Directory -Path (Split-Path $temporaryPath -Parent) -Force | Out-Null
$temporaryArgument = '--basetemp=' + $temporaryPath
Push-Location -LiteralPath (Join-Path $projectRoot 'backend')
try {
    foreach ($arguments in @(
        @('-m', 'pip', 'check'),
        @('-m', 'ruff', 'check', 'app', 'tests', 'migrations'),
        @('-m', 'ruff', 'format', '--check', 'app', 'tests', 'migrations'),
        @('-m', 'mypy'),
        @('-m', 'pytest', '--tb=short', '-o', $cache, $temporaryArgument, '--html=reports/phase3.html', '--self-contained-html', '--junitxml=reports/phase3.xml')
    )) {
        & '.\.venv\Scripts\python.exe' @arguments
        if ($LASTEXITCODE -ne 0) { throw "Backend check failed: $($arguments -join ' ')" }
    }
} finally { Pop-Location }
foreach ($environmentName in @('development', 'test')) {
    & (Join-Path $PSScriptRoot 'migrate-database.ps1') -Environment $environmentName -Action current
    & (Join-Path $PSScriptRoot 'migrate-database.ps1') -Environment $environmentName -Action check
}
& (Join-Path $projectRoot 'qa\.venv\Scripts\python.exe') -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Independent QA dependencies are inconsistent.' }
& (Join-Path $projectRoot 'backend\.venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'run_database_tests.py') --report-label phase3-database
if ($LASTEXITCODE -ne 0) { throw 'Independent PostgreSQL regression checks failed; inspect the saved report.' }
& (Join-Path $projectRoot 'backend\.venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'run_auth_tests.py')
if ($LASTEXITCODE -ne 0) { throw 'Independent authentication HTTP checks failed; inspect the saved report.' }
Write-Output 'Phase 3 backend, migration-drift, and independent authentication HTTP checks passed.'
