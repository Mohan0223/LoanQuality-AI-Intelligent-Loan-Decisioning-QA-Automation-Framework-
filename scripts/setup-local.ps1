[CmdletBinding()]
param(
    [string]$PythonExe = 'python',
    [string]$PostgresBin = 'C:\Program Files\PostgreSQL\18\bin',
    [switch]$InstallDependencies
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Assert-CompatiblePython {
    param([string]$ExecutablePath, [string]$Description)
    try {
        & $ExecutablePath -c "import struct, sys; sys.exit(0 if sys.version_info[:2] == (3, 13) and struct.calcsize('P') == 8 else 1)"
    } catch {
        throw "Could not execute $Description. Select a working 64-bit Python 3.13 with -PythonExe."
    }
    if ($LASTEXITCODE -ne 0) {
        throw "$Description must use 64-bit Python 3.13. Existing environments were preserved; inspect them before replacing anything."
    }
}

$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Push-Location -LiteralPath $projectRoot
try {
    Assert-CompatiblePython -ExecutablePath $PythonExe -Description 'The selected Python interpreter'
    # Check every existing environment before installing or changing either one.
    foreach ($environment in @('backend', 'qa')) {
        $environmentPath = Join-Path $projectRoot "$environment\.venv"
        $environmentPython = Join-Path $environmentPath 'Scripts\python.exe'
        if (Test-Path -LiteralPath $environmentPython) {
            Assert-CompatiblePython -ExecutablePath $environmentPython -Description "The $environment virtual environment"
        } elseif (Test-Path -LiteralPath $environmentPath) {
            throw "The $environment virtual environment is incomplete. It was preserved; inspect it before creating a replacement."
        }
    }
    foreach ($environment in @('backend', 'qa')) {
        $environmentPython = Join-Path $projectRoot "$environment\.venv\Scripts\python.exe"
        if (-not (Test-Path -LiteralPath $environmentPython)) {
            & $PythonExe -m venv "$environment/.venv"
            if ($LASTEXITCODE -ne 0) { throw "Could not create $environment virtual environment." }
            Assert-CompatiblePython -ExecutablePath $environmentPython -Description "The new $environment virtual environment"
        }
        if ($InstallDependencies) {
            $lockFile = if ($environment -eq 'backend') { 'backend/requirements-dev.txt' } else { 'qa/requirements.txt' }
            & $environmentPython -m pip install --require-hashes --cache-dir '.local/pip-cache' -r $lockFile
            if ($LASTEXITCODE -ne 0) { throw "Locked $environment dependency installation failed." }
        }
    }
    if ($InstallDependencies) {
        foreach ($nodeProject in @('frontend', 'postman')) {
            Push-Location -LiteralPath (Join-Path $projectRoot $nodeProject)
            try {
                & npm.cmd ci --cache (Join-Path $projectRoot '.local/npm-cache')
                if ($LASTEXITCODE -ne 0) { throw "Locked $nodeProject dependency installation failed." }
            } finally { Pop-Location }
        }
    }
    & '.\backend\.venv\Scripts\python.exe' '.\scripts\bootstrap_local.py' --postgres-bin $PostgresBin
    if ($LASTEXITCODE -ne 0) { throw 'Local PostgreSQL initialization failed.' }
} finally { Pop-Location }
