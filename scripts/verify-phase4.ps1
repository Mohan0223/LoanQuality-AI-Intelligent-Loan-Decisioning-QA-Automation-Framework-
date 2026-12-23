Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Push-Location -LiteralPath (Join-Path $projectRoot 'frontend')
try {
    & npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw 'Frontend TypeScript/build check failed.' }
} finally { Pop-Location }
$cache = 'cache_dir=' + (Join-Path $projectRoot ('.local\pytest-cache\' + [Environment]::UserName + '\backend'))
$temporaryPath = [IO.Path]::GetFullPath((Join-Path $projectRoot ('.local\test-temp\' + [Environment]::UserName + '\' + [guid]::NewGuid().ToString('N'))))
if (-not $temporaryPath.StartsWith($projectRoot + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Test temporary path escaped the workspace.' }
New-Item -ItemType Directory -Path (Split-Path $temporaryPath -Parent) -Force | Out-Null
Push-Location -LiteralPath (Join-Path $projectRoot 'backend')
try {
    foreach ($arguments in @(
        @('-m', 'pip', 'check'),
        @('-m', 'ruff', 'check', 'app', 'tests', 'migrations'),
        @('-m', 'ruff', 'format', '--check', 'app', 'tests', 'migrations'),
        @('-m', 'mypy'),
        @('-m', 'pytest', '--tb=short', '-o', $cache, ('--basetemp=' + $temporaryPath), '--html=reports/phase4-backend.html', '--self-contained-html', '--junitxml=reports/phase4-backend.xml')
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
& (Join-Path $projectRoot 'backend\.venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'run_database_tests.py') --report-label phase4-database
if ($LASTEXITCODE -ne 0) { throw 'Independent database regression failed.' }
& (Join-Path $projectRoot 'backend\.venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'run_auth_tests.py') --report-label phase4-auth-http
if ($LASTEXITCODE -ne 0) { throw 'Independent authentication HTTP regression failed.' }
& (Join-Path $projectRoot 'backend\.venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'run_frontend_tests.py')
if ($LASTEXITCODE -ne 0) { throw 'Independent browser checks failed; inspect the saved Phase 4 report.' }
Write-Output 'Phase 4 frontend build, backend, migration, SQL, HTTP and independent browser checks passed.'
