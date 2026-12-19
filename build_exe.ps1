#Requires -Version 5.1
<#
.SYNOPSIS
    Builds dist\Sigma.exe: a single Windows executable with Python inside.

.DESCRIPTION
    PyInstaller bundles Python, PySide6 and the dependencies. Users do not need
    Python installed. Data stays next to Sigma.exe:
    Memoire\, modeles\, llama\, .env, mcp.json, skills\, modele_pii\.
    llama-server.exe and the GGUF model are downloaded separately (installer.ps1
    or the guided setup), not inside the exe.

.PARAMETER SkipInstall
    Do not run pip install pyinstaller; use the installed version.

.EXAMPLE
    .\build_exe.ps1
#>
[CmdletBinding()]
param(
    [switch]$SkipInstall
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$root = $PSScriptRoot
Push-Location $root
try {
    $python = Join-Path $root '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python)) {
        throw 'Run installer.ps1 first: .venv is missing.'
    }
    if (-not $SkipInstall) {
        & $python -m pip install --disable-pip-version-check --quiet --upgrade pyinstaller
        if ($LASTEXITCODE -ne 0) {
            throw 'Could not install PyInstaller.'
        }
    }
    $arguments = @(
        '-m', 'PyInstaller',
        '--noconfirm', '--clean', '--onefile', '--windowed',
        '--name', 'Sigma',
        '--icon', (Join-Path $root 'logo.ico'),
        '--distpath', (Join-Path $root 'dist'),
        '--workpath', (Join-Path $root 'build\pyinstaller'),
        '--specpath', (Join-Path $root 'build'),
        '--add-data', ((Join-Path $root 'logo.png') + ';.'),
        '--add-data', ((Join-Path $root 'logo.ico') + ';.'),
        '--add-data', ((Join-Path $root 'logo_barre.png') + ';.'),
        '--add-data', ((Join-Path $root 'fonts') + ';fonts'),
        '--add-data', ((Join-Path $root 'assets') + ';assets'),
        '--add-data', ((Join-Path $root 'mcp.exemple.json') + ';.'),
        '--add-data', ((Join-Path $root 'entreprise.exemple.json') + ';.'),
        '--add-data', ((Join-Path $root 'skills.exemple') + ';skills.exemple'),
        (Join-Path $root 'sigma.pyw')
    )
    Write-Host 'Building Sigma.exe with PyInstaller...' -ForegroundColor Cyan
    & $python @arguments
    if ($LASTEXITCODE -ne 0) {
        throw 'PyInstaller failed.'
    }
    $exe = Join-Path $root 'dist\Sigma.exe'
    if (-not (Test-Path -LiteralPath $exe)) {
        throw 'dist\Sigma.exe was not created.'
    }
    $size = [Math]::Round((Get-Item -LiteralPath $exe).Length / 1MB, 1)
    Write-Host "Built: $exe ($size MB)" -ForegroundColor Green
} finally {
    Pop-Location
}
