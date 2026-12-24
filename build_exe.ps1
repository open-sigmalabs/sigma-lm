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

.PARAMETER SkipInstall
    Do not run pip install pyinstaller; use the installed version.

.PARAMETER SkipSign
    Do not sign Sigma.exe.

.EXAMPLE
    .\build_exe.ps1
#>
[CmdletBinding()]
param(
    [switch]$SkipInstall,
    [switch]$SkipSign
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

    Write-Host 'Building Sigma.exe with PyInstaller...' -ForegroundColor Cyan
    & $python @arguments
    if ($LASTEXITCODE -ne 0) {
        throw 'PyInstaller failed.'
    }
    $exe = Join-Path $root 'dist\Sigma.exe'
    if (-not (Test-Path -LiteralPath $exe)) {
        throw 'dist\Sigma.exe was not created.'
    }

    if (-not $SkipSign) {
        $cert = Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert |
            Where-Object { $_.Subject -like 'CN=Sigma*' -and $_.HasPrivateKey } |
            Sort-Object NotAfter -Descending |
            Select-Object -First 1
        if ($cert) {
            Write-Host 'Signing Sigma.exe (Authenticode SHA-256)...' -ForegroundColor Cyan
            $sig = Set-AuthenticodeSignature -FilePath $exe -Certificate $cert -HashAlgorithm SHA256 -TimestampServer 'http://timestamp.digicert.com'
            if ($sig.Status -notin @('Valid', 'UnknownError')) {
                throw "Sigma.exe signature failed: $($sig.Status) $($sig.StatusMessage)"
            }
            Write-Host "Signature: $($sig.Status)"
        } else {
            Write-Host 'Warning: no CN=Sigma code-signing certificate found; Sigma.exe not signed.' -ForegroundColor Yellow
        }
    }

    $hash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
    $size = [Math]::Round((Get-Item -LiteralPath $exe).Length / 1MB, 1)
    Write-Host "Built: $exe ($size MB)" -ForegroundColor Green
    Write-Host "SHA256: $hash"
} finally {
    Pop-Location
}
