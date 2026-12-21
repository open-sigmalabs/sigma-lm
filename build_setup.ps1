#Requires -Version 5.1
<#
.SYNOPSIS
    Builds dist\Sigma-Setup-<version>.exe: the Sigma web installer.

.DESCRIPTION
    The web installer (installateur_web.py and assets/installateur.html) shows a
    small white square with the Sigma logo for one second, then an HTML window
    that downloads Sigma.exe from the latest GitHub release of DEPOT_GITHUB,
    installs it for the current user in %LOCALAPPDATA%\Programs\Sigma, creates
    the Desktop and Start Menu shortcuts and opens Sigma.

    PyInstaller bundles Python, PySide6 (with QtWebEngine) and the page into one
    Windows executable. The exe is signed with the Sigma code-signing
    certificate when it is in the current user certificate store (Authenticode
    SHA-256 with timestamp).

.PARAMETER SkipSign
    Do not sign the setup exe.

.PARAMETER SkipInstall
    Do not run pip install pyinstaller; use the installed version.

.EXAMPLE
    .\build_setup.ps1
#>
[CmdletBinding()]
param(
    [switch]$SkipSign,
    [switch]$SkipInstall
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$root = $PSScriptRoot
Push-Location $root
try {
    $configPath = Join-Path $root 'config.py'
    $version = $null
    foreach ($line in Get-Content -LiteralPath $configPath -Encoding UTF8) {
        if ($line -match '^\s*VERSION\s*=\s*"([^"]+)"') {
            $version = $Matches[1]
            break
        }
    }
    if (-not $version) {
        throw 'VERSION not found in config.py.'
    }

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

    $name = "Sigma-Setup-$version"
    $arguments = @(
        '-m', 'PyInstaller',
        '--noconfirm', '--clean', '--onefile', '--windowed',
        '--name', $name,
        '--icon', (Join-Path $root 'logo.ico'),
        '--distpath', (Join-Path $root 'dist'),
        '--workpath', (Join-Path $root 'build\pyinstaller-setup'),
        '--specpath', (Join-Path $root 'build'),
        '--add-data', ((Join-Path $root 'logo.png') + ';.'),
        '--add-data', ((Join-Path $root 'logo.ico') + ';.'),
        '--add-data', ((Join-Path $root 'assets\installateur.html') + ';assets'),
        (Join-Path $root 'installateur_web.py')
    )

    Write-Host "Building Sigma web installer $version with PyInstaller..." -ForegroundColor Cyan
    & $python @arguments
    if ($LASTEXITCODE -ne 0) {
        throw 'PyInstaller failed.'
    }

    $setup = Join-Path $root ("dist\$name.exe")
    if (-not (Test-Path -LiteralPath $setup)) {
        throw "Setup exe not found: $setup"
    }

    if (-not $SkipSign) {
        $cert = Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert |
            Where-Object { $_.Subject -like 'CN=Sigma*' -and $_.HasPrivateKey } |
            Sort-Object NotAfter -Descending |
            Select-Object -First 1
        if ($cert) {
            Write-Host 'Signing the setup exe (Authenticode SHA-256)...' -ForegroundColor Cyan
            $sig = Set-AuthenticodeSignature -FilePath $setup -Certificate $cert -HashAlgorithm SHA256 -TimestampServer 'http://timestamp.digicert.com'
            if ($sig.Status -notin @('Valid', 'UnknownError')) {
                throw "Setup signature failed: $($sig.Status) $($sig.StatusMessage)"
            }
            Write-Host "Signature: $($sig.Status)"
        } else {
            Write-Host 'Warning: no CN=Sigma code-signing certificate found; setup exe not signed.' -ForegroundColor Yellow
        }
    }

    $hash = (Get-FileHash -LiteralPath $setup -Algorithm SHA256).Hash.ToLowerInvariant()
    $size = [Math]::Round((Get-Item -LiteralPath $setup).Length / 1MB, 1)
    Write-Host "Built: $setup ($size MB)" -ForegroundColor Green
    Write-Host "SHA256: $hash"
} finally {
    Pop-Location
}
