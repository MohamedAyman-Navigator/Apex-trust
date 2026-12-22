[CmdletBinding()]
param([switch]$DemoOtpConsole)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Python)) { throw 'Run scripts\setup.ps1 first.' }
$Previous = $env:DEMO_OTP_CONSOLE
try {
    if ($DemoOtpConsole) {
        Write-Warning 'Classroom codes are visible on this console. Keep it out of recordings.'
        $env:DEMO_OTP_CONSOLE = '1'
    }
    & $Python (Join-Path $Root 'v2-secure\app.py')
    if ($LASTEXITCODE) { throw "Secure service exited with code $LASTEXITCODE." }
} finally {
    $env:DEMO_OTP_CONSOLE = $Previous
}
