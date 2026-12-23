Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$temporaryPath = Join-Path $projectRoot ('.local/test-temp/' + [Environment]::UserName + '/' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path (Split-Path $temporaryPath -Parent) -Force | Out-Null
$cache = 'cache_dir=' + (Join-Path $projectRoot ('.local/pytest-cache/' + [Environment]::UserName + '/core-backend'))
Push-Location -LiteralPath (Join-Path $projectRoot 'backend')
try {
    foreach ($arguments in @(
        @('-m', 'pip', 'check'),
        @('-m', 'ruff', 'check', 'app', 'tests', 'migrations'),
        @('-m', 'ruff', 'format', '--check', 'app', 'tests', 'migrations'),
        @('-m', 'mypy'),
        @('-m', 'pytest', '--tb=short', '-o', $cache, ('--basetemp=' + $temporaryPath), '--html=reports/core-backend.html', '--self-contained-html', '--junitxml=reports/core-backend.xml')
    )) {
        & './.venv/Scripts/python.exe' @arguments
        if ($LASTEXITCODE -ne 0) { throw 'Required core backend check failed.' }
    }
} finally { Pop-Location }
& (Join-Path $projectRoot 'backend/.venv/Scripts/python.exe') -c "import sys; sys.path.insert(0, 'scripts'); from run_frontend_tests import junit_is_green; from pathlib import Path; sys.exit(0 if junit_is_green(Path('backend/reports/core-backend.xml')) else 1)"
if ($LASTEXITCODE -ne 0) { throw 'Core backend report is empty/skipped/invalid.' }
