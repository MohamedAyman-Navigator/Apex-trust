<#
.SYNOPSIS
    Check existing local report files and show the severity table offline.
.DESCRIPTION
    This is a report QA step only. It never starts a scanner or connects to a site.
    HTML is checked for presence and size only. It is never rendered or executed.
.PARAMETER RequireComplete
    Require a nonempty HTML and valid JSON export for both editions.
#>
[CmdletBinding()]
param([switch]$RequireComplete)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Missing = @()
$AnyJson = $false
Write-Host 'Offline report QA only. No scan will run.'

foreach ($Edition in 'before', 'after') {
    foreach ($Format in 'html', 'json') {
        $Relative = "scans\$Edition\zap_report.$Format"
        $Path = Join-Path $Root $Relative
        if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
            $Missing += $Relative
            Write-Host "Pending    $Relative"
            continue
        }
        $File = Get-Item -LiteralPath $Path
        if ($File.Length -eq 0) {
            throw "Empty export at $Relative. Provide a complete report."
        }
        if ($Format -eq 'json') { $AnyJson = $true }
        Write-Host "Present    $Relative"
    }
}

if ($AnyJson) {
    $Python = Join-Path $Root '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
        $Python = (Get-Command -Name python.exe -CommandType Application -ErrorAction SilentlyContinue |
            Select-Object -First 1).Source
        if (-not $Python) { throw 'Run scripts\setup.ps1 to prepare the project Python environment.' }
    }
    & $Python (Join-Path $PSScriptRoot 'summarize_zap_reports.py')
    if ($LASTEXITCODE -ne 0) { throw 'The saved report data did not pass validation.' }
} else {
    Write-Host 'No JSON exports are available yet. Place reviewed files at the pending paths above.'
}

if ($RequireComplete -and $Missing.Count) {
    throw 'Report QA requires both HTML and JSON exports in each folder.'
}
