Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Push-Location -LiteralPath $projectRoot
try {
    $targets = @('qa/clients', 'qa/fixtures/http.py', 'qa/fixtures/sql.py', 'qa/tests/auth', 'qa/tests/database/test_transactions.py', 'qa/newman/run.py', 'scripts/run_auth_tests.py', 'scripts/run_database_tests.py', 'postman/build_collection.py')
    & 'backend/.venv/Scripts/python.exe' -m ruff check --config backend/pyproject.toml @targets
    if ($LASTEXITCODE -ne 0) { throw 'API/database QA lint failed.' }
    & 'backend/.venv/Scripts/python.exe' -m ruff format --check --config backend/pyproject.toml @targets
    if ($LASTEXITCODE -ne 0) { throw 'API/database QA formatting failed.' }
    & 'qa/.venv/Scripts/python.exe' -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'Independent QA dependency check failed.' }
    & 'backend/.venv/Scripts/python.exe' scripts/run_auth_tests.py --report-label phase11-auth-http
    if ($LASTEXITCODE -ne 0) { throw 'Independent live HTTP regression failed.' }
    & 'backend/.venv/Scripts/python.exe' scripts/run_database_tests.py --report-label phase11-database
    if ($LASTEXITCODE -ne 0) { throw 'Independent PostgreSQL regression failed.' }
    & 'backend/.venv/Scripts/python.exe' scripts/run_auth_tests.py --newman
    if ($LASTEXITCODE -ne 0) { throw 'Newman positive journey failed.' }
    & 'backend/.venv/Scripts/python.exe' scripts/run_auth_tests.py --newman --probe
    if ($LASTEXITCODE -ne 1) { throw 'Newman diagnostic probe did not exit exactly 1.' }
    $probe = Get-Content -LiteralPath 'qa/reports/phase11-newman-probe.json' -Raw | ConvertFrom-Json
    if ($probe.requests -ne 27 -or $probe.failures -ne 1 -or $probe.passed) { throw 'Unexpected probe counts.' }
    $failedAssertions = @($probe.cases | ForEach-Object { $_.assertions } | Where-Object { $_.failed })
    if ($failedAssertions.Count -ne 1 -or $failedAssertions[0].name -ne 'INTENTIONAL_NEWMAN_PROBE') { throw 'The intentional probe assertion was not the sole failure.' }
    & node --test postman/report.test.cjs
    if ($LASTEXITCODE -ne 0) { throw 'Safe reporter unit checks failed.' }
    & 'backend/.venv/Scripts/python.exe' -m unittest discover -s scripts/tests -v
    if ($LASTEXITCODE -ne 0) { throw 'Existing report/evidence checks failed.' }
    & 'backend/.venv/Scripts/python.exe' scripts/build_manual_workbooks.py
    if ($LASTEXITCODE -ne 0) { throw 'RTM/manual-workbook checks failed.' }
    Push-Location -LiteralPath (Join-Path $projectRoot 'postman')
    try {
        & npm.cmd audit --audit-level=critical
        if ($LASTEXITCODE -ne 0) { throw 'Critical tooling advisory or unavailable audit; verification cannot pass.' }
    } finally { Pop-Location }
    Write-Output 'Phase 11 HTTP, PostgreSQL, Newman and report gates passed; legacy high/moderate advisories remain explicitly recorded.'
    $global:LASTEXITCODE = 0
} finally { Pop-Location }
