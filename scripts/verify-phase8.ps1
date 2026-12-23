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
        @('-m', 'pytest', '--tb=short', '-o', $cache, ('--basetemp=' + $temporaryPath), '--html=reports/phase8-backend.html', '--self-contained-html', '--junitxml=reports/phase8-backend.xml')
    )) {
        & '.\.venv\Scripts\python.exe' @arguments
        if ($LASTEXITCODE -ne 0) { throw "Backend check failed: $($arguments -join ' ')" }
    }
} finally { Pop-Location }
Push-Location -LiteralPath $projectRoot
try {
    $qaTargets = @('qa/tests/auth', 'qa/tests/frontend', 'qa/fixtures/loan_cleanup.py', 'qa/fixtures/finance_oracle.py', 'qa/fixtures/kyc.py', 'scripts/run_auth_tests.py', 'scripts/run_frontend_tests.py', 'scripts/run_database_tests.py')
    & (Join-Path $projectRoot 'backend/.venv/Scripts/python.exe') -m ruff check --config backend/pyproject.toml @qaTargets
    if ($LASTEXITCODE -ne 0) { throw 'Independent loan/account QA lint check failed.' }
    & (Join-Path $projectRoot 'backend/.venv/Scripts/python.exe') -m ruff format --check --config backend/pyproject.toml @qaTargets
    if ($LASTEXITCODE -ne 0) { throw 'Independent loan/account QA formatting check failed.' }
} finally { Pop-Location }
foreach ($environmentName in @('development', 'test')) {
    & (Join-Path $PSScriptRoot 'migrate-database.ps1') -Environment $environmentName -Action current
    & (Join-Path $PSScriptRoot 'migrate-database.ps1') -Environment $environmentName -Action check
}
& (Join-Path $projectRoot 'qa\.venv\Scripts\python.exe') -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Independent QA dependencies are inconsistent.' }
& (Join-Path $projectRoot 'backend\.venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'run_database_tests.py') --report-label phase8-database
if ($LASTEXITCODE -ne 0) { throw 'Independent database regression failed.' }
& (Join-Path $projectRoot 'backend\.venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'run_auth_tests.py') --report-label phase8-auth-http
if ($LASTEXITCODE -ne 0) { throw 'Independent authentication HTTP regression failed.' }
& (Join-Path $projectRoot 'backend\.venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'run_frontend_tests.py') --phase phase8
if ($LASTEXITCODE -ne 0) { throw 'Independent browser checks failed; inspect the saved Phase 8 report.' }
Write-Output 'Phase 8 frontend build, backend, migration, SQL, HTTP and independent browser checks passed.'



