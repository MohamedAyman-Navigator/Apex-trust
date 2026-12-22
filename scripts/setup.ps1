# From any working directory. Existing secrets, data and valid TLS material survive re-runs.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$OldTemp = $env:TEMP
$OldTmp = $env:TMP
Push-Location -LiteralPath $Root
try {
    $Scratch = Join-Path $Root '.venv-temp'
    New-Item -ItemType Directory -Path $Scratch -Force | Out-Null
    $env:TEMP = $Scratch
    $env:TMP = $Scratch
    $Python = Join-Path $Root '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $Python)) {
        if (Get-Command py.exe -ErrorAction SilentlyContinue) {
            & py.exe -3 -m venv .venv
        } else {
            & python.exe -m venv .venv
        }
        if ($LASTEXITCODE) { throw 'Could not create the virtual environment. Install Python 3.12 or later.' }
    }
    & $Python -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)"
    if ($LASTEXITCODE) { throw 'Use Python 3.12 or later for these dependency pins.' }
    & $Python -m pip install --disable-pip-version-check --no-cache-dir -r requirements.txt
    if ($LASTEXITCODE) { throw 'Dependency installation failed.' }
    & $Python -m pip check
    if ($LASTEXITCODE) { throw 'Dependency check failed.' }
    foreach ($Task in 'scripts\bootstrap.py', 'v1-baseline\seed.py', 'v2-secure\seed.py') {
        & $Python $Task
        if ($LASTEXITCODE) { throw "Failed during $Task" }
    }
    foreach ($Folder in 'scans\before', 'scans\after') {
        New-Item -ItemType Directory -Path $Folder -Force | Out-Null
    }
    Write-Host 'Ready. Use scripts\run_baseline.ps1 or scripts\run_secure.ps1 -DemoOtpConsole.'
} finally {
    $env:TEMP = $OldTemp
    $env:TMP = $OldTmp
    Pop-Location
}
