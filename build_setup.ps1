#Requires -Version 5.1
<#
.SYNOPSIS
    Builds dist\Sigma-Setup-<version>.exe: the lightweight Sigma installer.

.DESCRIPTION
    The installer (installateur.cs) is a small native Windows executable compiled
    with the .NET Framework C# compiler (csc.exe). It shows a small white square
    with the Sigma logo for one second, then a dark window that downloads
    Sigma.exe from the latest GitHub release of DEPOT_GITHUB, verifies its
    SHA-256 against the release SHA256SUMS file (or SIGMA_SETUP_SHA256), installs
    it for the current user in %LOCALAPPDATA%\Programs\Sigma, creates the Desktop
    and Start Menu shortcuts and opens Sigma.

    The exe is signed with the Sigma code-signing certificate when it is in the
    current user certificate store (Authenticode SHA-256 with timestamp). The
    signed hash is written to dist\Sigma-Setup-<version>.exe.sha256.

.PARAMETER SkipSign
    Do not sign the setup exe.

.PARAMETER RequireSign
    Fail when no code-signing certificate is found.

.PARAMETER SkipInstall
    Kept for compatibility; the C# compiler is part of Windows.

.EXAMPLE
    .\build_setup.ps1
#>
[CmdletBinding()]
param(
    [switch]$SkipSign,
    [switch]$RequireSign,
    [switch]$SkipInstall
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Get-SigmaCertificate {
    $thumbprint = $env:SIGMA_SIGN_CERT_THUMBPRINT
    if ($thumbprint) {
        $byThumb = Get-ChildItem Cert:\CurrentUser\My |
            Where-Object { $_.Thumbprint -eq $thumbprint -and $_.HasPrivateKey } |
            Select-Object -First 1
        if ($byThumb) { return $byThumb }
    }
    return Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert |
        Where-Object { $_.Subject -like 'CN=Sigma*' -and $_.HasPrivateKey } |
        Sort-Object NotAfter -Descending |
        Select-Object -First 1
}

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

    $csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
    if (-not (Test-Path -LiteralPath $csc)) {
        $csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe'
    }
    if (-not (Test-Path -LiteralPath $csc)) {
        throw 'C# compiler not found (.NET Framework 4.x is required).'
    }

    $source = Join-Path $root 'installateur.cs'
    $logo = Join-Path $root 'logo.png'
    $icon = Join-Path $root 'logo.ico'
    foreach ($fichier in @($source, $logo, $icon)) {
        if (-not (Test-Path -LiteralPath $fichier)) {
            throw "Missing installer input: $fichier"
        }
    }

    $name = "Sigma-Setup-$version"
    $dist = Join-Path $root 'dist'
    New-Item -ItemType Directory -Force -Path $dist | Out-Null
    $setup = Join-Path $dist "$name.exe"

    Write-Host "Building Sigma lightweight installer $version with csc..." -ForegroundColor Cyan
    & $csc /nologo /target:winexe /optimize+ /debug- /platform:anycpu "/out:$setup" `
        "/win32icon:$icon" "/resource:${logo},SigmaSetup.logo.png" `
        /r:System.dll /r:System.Drawing.dll /r:System.Windows.Forms.dll $source
    if ($LASTEXITCODE -ne 0) {
        throw 'C# compilation failed.'
    }

    if (-not (Test-Path -LiteralPath $setup)) {
        throw "Setup exe not found: $setup"
    }

    $signatureStatus = 'NotSigned'
    if (-not $SkipSign) {
        $cert = Get-SigmaCertificate
        if ($cert) {
            Write-Host 'Signing the setup exe (Authenticode SHA-256)...' -ForegroundColor Cyan
            $sig = Set-AuthenticodeSignature -FilePath $setup -Certificate $cert -HashAlgorithm SHA256 -TimestampServer 'http://timestamp.digicert.com'
            if ($sig.Status -notin @('Valid', 'UnknownError')) {
                throw "Setup signature failed: $($sig.Status) $($sig.StatusMessage)"
            }
            $signatureStatus = [string]$sig.Status
            Write-Host "Signature: $signatureStatus"
        } elseif ($RequireSign) {
            throw 'No CN=Sigma code-signing certificate found; setup exe cannot be signed.'
        } else {
            Write-Host 'Warning: no CN=Sigma code-signing certificate found; setup exe not signed.' -ForegroundColor Yellow
        }
    }

    $hash = (Get-FileHash -LiteralPath $setup -Algorithm SHA256).Hash.ToLowerInvariant()
    $size = [Math]::Round((Get-Item -LiteralPath $setup).Length / 1KB, 1)
    [System.IO.File]::WriteAllText(
        ($setup + '.sha256'),
        "$hash  $name.exe`n",
        (New-Object System.Text.UTF8Encoding($false))
    )
    Write-Host "Built: $setup ($size KB)" -ForegroundColor Green
    Write-Host "SHA256: $hash"
} finally {
    Pop-Location
}
