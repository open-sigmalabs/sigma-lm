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

    Unused PySide6 modules are excluded to make Sigma.exe smaller and faster to
    start. QtWebEngine is excluded: the map block uses a lightweight static image
    (carte_statique.py) instead of a web engine. The hook in build_hooks\ keeps
    only the English and French Qt translations.

    The build sets SOURCE_DATE_EPOCH (from the git commit when not provided),
    PYTHONHASHSEED=0 and TZ=UTC so two builds from the same source are
    byte-identical before signing. With -Repro, two builds are made and their
    SHA-256 hashes must match, otherwise the script fails. The signed hash is
    written to dist\Sigma.exe.sha256 and dist\build-manifest.json.

.PARAMETER SkipInstall
    Do not run pip install pyinstaller; use the installed version.

.PARAMETER SkipSign
    Do not sign Sigma.exe.

.PARAMETER RequireSign
    Fail when no code-signing certificate is found.

.PARAMETER Repro
    Build twice without signing and check that both unsigned hashes match.

.EXAMPLE
    .\build_exe.ps1
#>
[CmdletBinding()]
param(
    [switch]$SkipInstall,
    [switch]$SkipSign,
    [switch]$RequireSign,
    [switch]$Repro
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

function Write-Utf8NoBom {
    param([string]$Path, [string]$Text)
    [System.IO.File]::WriteAllText(
        $Path,
        $Text,
        (New-Object System.Text.UTF8Encoding($false))
    )
}

$root = $PSScriptRoot
Push-Location $root
try {
    $python = Join-Path $root '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python)) {
        $pythonCmd = Get-Command python -ErrorAction SilentlyContinue
        if (-not $pythonCmd) {
            throw 'Run installer.ps1 first: .venv is missing.'
        }
        $python = $pythonCmd.Source
    }
    if (-not $SkipInstall) {
        & $python -m pip install --disable-pip-version-check --quiet --upgrade pyinstaller
        if ($LASTEXITCODE -ne 0) {
            throw 'Could not install PyInstaller.'
        }
    }

    # Reproducible build environment: fixed archive timestamps and hash seed.
    if (-not $env:SOURCE_DATE_EPOCH) {
        $epoch = $null
        try {
            $epoch = (& git -C $root log -1 --format=%ct 2>$null | Out-String).Trim()
        } catch {
            $epoch = $null
        }
        if ($epoch -and ($epoch -match '^\d+$')) {
            $env:SOURCE_DATE_EPOCH = $epoch
        }
    }
    $env:PYTHONHASHSEED = '0'
    $env:TZ = 'UTC'

    $version = '0.0.0'
    foreach ($line in Get-Content -LiteralPath (Join-Path $root 'config.py') -Encoding UTF8) {
        if ($line -match '^\s*VERSION\s*=\s*"([^"]+)"') {
            $version = $Matches[1]
            break
        }
    }

    # PySide6 modules that Sigma does not import. Excluding them removes their
    # DLLs, plugins and translations from Sigma.exe.
    $excludedModules = @(
        'Qt3DAnimation', 'Qt3DCore', 'Qt3DExtras', 'Qt3DInput', 'Qt3DLogic', 'Qt3DRender',
        'QtAxContainer', 'QtBluetooth', 'QtCanvasPainter', 'QtCharts', 'QtConcurrent', 'QtDBus',
        'QtDataVisualization', 'QtDesigner', 'QtGraphs', 'QtGraphsWidgets', 'QtHelp', 'QtHttpServer',
        'QtLabsStyleKit', 'QtLocation', 'QtMultimedia', 'QtMultimediaWidgets', 'QtNetworkAuth',
        'QtNfc', 'QtOpenGL', 'QtOpenGLWidgets', 'QtPdfWidgets', 'QtPositioning', 'QtPrintSupport',
        'QtQml', 'QtQuick', 'QtQuick3D', 'QtQuickControls2', 'QtQuickTest', 'QtQuickWidgets',
        'QtRemoteObjects', 'QtScxml', 'QtSensors', 'QtSerialBus', 'QtSerialPort',
        'QtSpatialAudio', 'QtSql', 'QtStateMachine', 'QtSvg', 'QtSvgWidgets', 'QtTest',
        'QtTextToSpeech', 'QtUiTools', 'QtWebChannel', 'QtWebEngineCore', 'QtWebEngineQuick',
        'QtWebEngineWidgets', 'QtWebSockets', 'QtWebView', 'QtXml'
    )

    $arguments = @(
        '-m', 'PyInstaller',
        '--noconfirm', '--clean', '--onefile', '--windowed',
        '--name', 'Sigma',
        '--icon', (Join-Path $root 'logo.ico'),
        '--distpath', (Join-Path $root 'dist'),
        '--workpath', (Join-Path $root 'build\pyinstaller'),
        '--specpath', (Join-Path $root 'build'),
        '--additional-hooks-dir', (Join-Path $root 'build_hooks'),
        '--hidden-import', 'sounddevice',
        '--hidden-import', 'numpy',
        '--hidden-import', 'onnxruntime',
        '--hidden-import', 'tokenizers',
        '--add-data', ((Join-Path $root 'logo.png') + ';.'),
        '--add-data', ((Join-Path $root 'logo.ico') + ';.'),
        '--add-data', ((Join-Path $root 'logo_barre.png') + ';.'),
        '--add-data', ((Join-Path $root 'assets') + ';assets'),
        '--add-data', ((Join-Path $root 'locales') + ';locales'),
        '--add-data', ((Join-Path $root 'mcp.exemple.json') + ';.'),
        '--add-data', ((Join-Path $root 'entreprise.exemple.json') + ';.'),
        '--add-data', ((Join-Path $root 'skills.exemple') + ';skills.exemple')
    )
    foreach ($module in $excludedModules) {
        $arguments += @('--exclude-module', "PySide6.$module")
    }
    $arguments += (Join-Path $root 'sigma.pyw')

    $exe = Join-Path $root 'dist\Sigma.exe'

    $invokeBuild = {
        Write-Host 'Building Sigma.exe with PyInstaller...' -ForegroundColor Cyan
        & $python @arguments | Out-Host
        if ($LASTEXITCODE -ne 0) {
            throw 'PyInstaller failed.'
        }
        if (-not (Test-Path -LiteralPath $exe)) {
            throw 'dist\Sigma.exe was not created.'
        }
    }

    & $invokeBuild
    $unsignedHash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
    $reproOk = $false
    if ($Repro) {
        & $invokeBuild
        $secondHash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($secondHash -ne $unsignedHash) {
            throw "Build not reproducible: $unsignedHash != $secondHash"
        }
        Write-Host "Reproducibility: OK ($unsignedHash)" -ForegroundColor Green
        $unsignedHash = $secondHash
        $reproOk = $true
    }

    $signatureStatus = 'NotSigned'
    if (-not $SkipSign) {
        $cert = Get-SigmaCertificate
        if ($cert) {
            Write-Host 'Signing Sigma.exe (Authenticode SHA-256)...' -ForegroundColor Cyan
            $sig = Set-AuthenticodeSignature -FilePath $exe -Certificate $cert -HashAlgorithm SHA256 -TimestampServer 'http://timestamp.digicert.com'
            if ($sig.Status -notin @('Valid', 'UnknownError')) {
                throw "Sigma.exe signature failed: $($sig.Status) $($sig.StatusMessage)"
            }
            $signatureStatus = [string]$sig.Status
            Write-Host "Signature: $signatureStatus"
        } elseif ($RequireSign) {
            throw 'No CN=Sigma code-signing certificate found; Sigma.exe cannot be signed.'
        } else {
            Write-Host 'Warning: no CN=Sigma code-signing certificate found; Sigma.exe not signed.' -ForegroundColor Yellow
        }
    }

    $hash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
    $size = [Math]::Round((Get-Item -LiteralPath $exe).Length / 1MB, 1)
    Write-Utf8NoBom -Path ($exe + '.sha256') -Text "$hash  Sigma.exe`n"
    $manifest = [ordered]@{
        name = 'Sigma.exe'
        version = $version
        source_date_epoch = $env:SOURCE_DATE_EPOCH
        python_hash_seed = $env:PYTHONHASHSEED
        unsigned_sha256 = $unsignedHash
        sha256 = $hash
        reproducible = [bool]$reproOk
        signature_status = $signatureStatus
    }
    Write-Utf8NoBom -Path (Join-Path $root 'dist\build-manifest.json') -Text (
        ($manifest | ConvertTo-Json -Depth 4) + "`n"
    )
    Write-Host "Built: $exe ($size MB)" -ForegroundColor Green
    Write-Host "SHA256: $hash"
} finally {
    Pop-Location
}
