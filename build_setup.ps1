#Requires -Version 5.1
<#
.SYNOPSIS
    Builds dist\Sigma-Setup-<version>.exe: a setup wizard that installs Sigma.exe
    for the current user and creates shortcuts.

.DESCRIPTION
    Inno Setup compiles setup_sigma.iss. The wizard installs Sigma.exe, LICENSE
    and README.md into %LOCALAPPDATA%\Programs\Sigma, with a Start Menu shortcut
    and a Desktop shortcut (both checked by default), an uninstaller, and a
    "Launch Sigma" checkbox on the last page. User data stays in the install
    folder and is kept by upgrades and uninstalls.

    Build dist\Sigma.exe first with build_exe.ps1. When the Sigma code-signing
    certificate is in the current user certificate store, the setup exe is
    signed with it (Authenticode SHA-256 with timestamp).

.PARAMETER SkipSign
    Do not sign the setup exe.

.EXAMPLE
    .\build_setup.ps1
#>
[CmdletBinding()]
param(
    [switch]$SkipSign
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
    $numeric = ($version -split '-')[0]
    $parts = @($numeric -split '\.')
    while ($parts.Count -lt 4) { $parts += '0' }
    $numeric = ($parts[0..3] -join '.')

    $exe = Join-Path $root 'dist\Sigma.exe'
    if (-not (Test-Path -LiteralPath $exe)) {
        throw 'dist\Sigma.exe is missing. Run build_exe.ps1 first.'
    }

    $iscc = $null
    foreach ($candidate in @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Inno Setup 6\ISCC.exe'),
        (Join-Path $env:ProgramFiles 'Inno Setup 6\ISCC.exe'),
        (Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe')
    )) {
        if ($candidate -and (Test-Path -LiteralPath $candidate)) {
            $iscc = $candidate
            break
        }
    }
    if (-not $iscc) {
        $cmd = Get-Command 'ISCC.exe' -ErrorAction SilentlyContinue
        if ($cmd) { $iscc = $cmd.Source }
    }
    if (-not $iscc) {
        throw 'Inno Setup 6 (ISCC.exe) is not installed. Install it from https://jrsoftware.org/isdl.php.'
    }

    Write-Host "Building Sigma setup $version with Inno Setup..." -ForegroundColor Cyan
    $iss = Join-Path $root 'setup_sigma.iss'
    & $iscc "/DMyAppVersion=$version" "/DMyAppVersionNumeric=$numeric" $iss
    if ($LASTEXITCODE -ne 0) {
        throw 'Inno Setup failed.'
    }

    $setup = Join-Path $root ("dist\Sigma-Setup-$version.exe")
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
