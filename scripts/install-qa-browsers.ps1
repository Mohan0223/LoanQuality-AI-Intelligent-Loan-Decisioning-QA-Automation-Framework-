Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$browserPath = Join-Path $projectRoot '.local/playwright-browsers'
$previousPath = $env:PLAYWRIGHT_BROWSERS_PATH
try {
    $env:PLAYWRIGHT_BROWSERS_PATH = $browserPath
    & (Join-Path $projectRoot 'qa/.venv/Scripts/python.exe') -m playwright install chromium firefox webkit
    if ($LASTEXITCODE -ne 0) { throw 'Pinned Playwright browser installation failed.' }
} finally {
    if ($null -eq $previousPath) { Remove-Item Env:PLAYWRIGHT_BROWSERS_PATH -ErrorAction SilentlyContinue }
    else { $env:PLAYWRIGHT_BROWSERS_PATH = $previousPath }
}
