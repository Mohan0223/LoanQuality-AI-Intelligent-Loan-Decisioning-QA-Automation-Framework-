param([switch]$AllBrowsers)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Push-Location -LiteralPath $projectRoot
try {
    $qaTargets = @('qa/pages', 'qa/flows', 'qa/fixtures/accounts.py', 'qa/fixtures/artifacts.py', 'qa/fixtures/browser.py', 'qa/conftest.py', 'qa/tests/frontend', 'qa/tests/smoke/test_frontend.py', 'qa/diagnostics/failure_probe.py', 'scripts/run_frontend_tests.py', 'scripts/tests')
    & 'backend/.venv/Scripts/python.exe' -m ruff check --config backend/pyproject.toml @qaTargets
    if ($LASTEXITCODE -ne 0) { throw 'Browser framework lint failed.' }
    & 'backend/.venv/Scripts/python.exe' -m ruff format --check --config backend/pyproject.toml @qaTargets
    if ($LASTEXITCODE -ne 0) { throw 'Browser framework formatting failed.' }
    & 'backend/.venv/Scripts/python.exe' -m unittest discover -s scripts/tests -v
    if ($LASTEXITCODE -ne 0) { throw 'Report/evidence gate regression failed.' }
    & 'backend/.venv/Scripts/python.exe' scripts/build_manual_workbooks.py
    if ($LASTEXITCODE -ne 0) { throw 'Manual QA traceability validation failed.' }
    Push-Location -LiteralPath (Join-Path $projectRoot 'frontend')
    try {
        & npm.cmd run build
        if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
    } finally { Pop-Location }
    $engines = @('edge')
    if ($AllBrowsers) { $engines = @('edge', 'chromium', 'firefox', 'webkit') }
    foreach ($engine in $engines) {
        & 'backend/.venv/Scripts/python.exe' scripts/run_frontend_tests.py --phase phase10 --browser $engine
        if ($LASTEXITCODE -ne 0) { throw "Required $engine browser regression failed." }
    }
    $probeStarted = [DateTime]::UtcNow
    & 'backend/.venv/Scripts/python.exe' scripts/run_frontend_tests.py --phase phase10 --browser edge --probe
    if ($LASTEXITCODE -ne 1) { throw 'The intentional diagnostic failure did not exit exactly 1.' }
    $probe = [xml](Get-Content -LiteralPath 'qa/reports/phase10-edge-failure-probe.xml' -Raw)
    if ($probe.testsuites.testsuite.tests -ne '1' -or $probe.testsuites.testsuite.failures -ne '1' -or $probe.testsuites.testsuite.errors -ne '0') { throw 'The probe failed for an unexpected reason.' }
    if ($probe.testsuites.testsuite.testcase.failure.InnerText -notmatch 'INTENTIONAL_DIAGNOSTIC_PROBE') { throw 'The expected probe assertion was not reached.' }
    $probeContexts = @(Get-ChildItem -LiteralPath 'qa/reports/phase10-artifacts' -Recurse -Filter context.json | Where-Object { $_.LastWriteTimeUtc -ge $probeStarted } | ForEach-Object {
        $metadata = Get-Content -LiteralPath $_.FullName -Raw | ConvertFrom-Json
        if ($metadata.test_id -eq 'diagnostics/failure_probe.py::test_intentional_public_diagnostic_failure') { $_ }
    })
    if ($probeContexts.Count -ne 1) { throw 'Fresh diagnostic context evidence was not found.' }
    foreach ($artifact in @('failure.png', 'trace.zip', 'failure.webm')) {
        $artifactPath = Join-Path $probeContexts[0].DirectoryName $artifact
        if (-not (Test-Path -LiteralPath $artifactPath) -or (Get-Item -LiteralPath $artifactPath).Length -le 0) { throw "Missing diagnostic artifact: $artifact" }
    }
    Write-Output 'Phase 10 selected browser, build, static and evidence gates passed; intentional diagnostic failure is recorded separately.'
    $global:LASTEXITCODE = 0
} finally { Pop-Location }
