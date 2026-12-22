$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Python)) { throw 'Run scripts\setup.ps1 first.' }
Write-Warning 'Classroom prototype on loopback only. Use fictional v1 credentials only.'
& $Python (Join-Path $Root 'v1-baseline\app.py')
exit $LASTEXITCODE
