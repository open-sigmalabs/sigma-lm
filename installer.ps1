#Requires -Version 5.1
<#
.SYNOPSIS
    Installs Sigma in an isolated Python 3.12 virtual environment and creates a Desktop shortcut.

.DESCRIPTION
    Run from a cloned repository, Sigma is installed in place.
    Run remotely (irm ... | iex), the repository archive is downloaded to %LOCALAPPDATA%\Sigma.
    The installer also downloads llama.cpp (llama-server.exe, about 28 MB) into llama\\.
    The local model is not downloaded during installation: at first launch Sigma asks
    which model you want and downloads it into modeles\. Use -Model to download a model
    during installation. A transcript is written to installation.log in the installation
    folder.

.PARAMETER InstallDir
    Overrides the installation folder.

.PARAMETER Branch
    Branch downloaded in remote mode when -Commit is empty. Default: main.

.PARAMETER Commit
    Commit (or tag) pinned for remote mode. Default: the verified release commit.
    The archive SHA-256 must match before any file is extracted.

.PARAMETER ArchiveSha256
    Expected SHA-256 of the downloaded source archive. Required when -Commit or
    -Branch changes the default source.

.PARAMETER Model
    Optional local model to download during installation: a number from 1 to 5, a short
    name (gemma-3-1b-it, qwen3-1.7b, gemma-3-4b-it, qwen3-4b, ling-3.0-tiny) or a file name. By default
    no model is downloaded: Sigma asks which model you want at first launch.

.PARAMETER SkipModel
    Do not download llama.cpp and the local model. Sigma then needs a local server already
    running at http://127.0.0.1:1234.

.PARAMETER NoLaunch
    Do not offer to start Sigma at the end of the installation.

.PARAMETER NoPause
    Do not wait for Enter before closing when the installation fails.

.PARAMETER Locked
    Install the frozen dependencies of requirements.lock (exact versions, SHA-256 hashes,
    wheels only; Windows x64 / Python 3.12) instead of requirements.txt. Opt-in.

.EXAMPLE
    .\installer.ps1

.EXAMPLE
    irm https://raw.githubusercontent.com/open-sigmalabs/sigma-lm/main/installer.ps1 | iex
#>
[CmdletBinding()]
param(
    [string]$InstallDir,
    [ValidatePattern('^[\w.\-/]+$')]
    [string]$Branch = 'main',
    [string]$Commit = '1974e89dfd5b756c11180ee22cadec90c22b2293',
    [string]$ArchiveSha256 = '',
    [string]$Model = '',
    [switch]$SkipModel,
    [switch]$NoLaunch,
    [switch]$NoPause,
    [switch]$Locked
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$AppName       = 'Sigma'
$RepoOwner     = 'open-sigmalabs'
$RepoName      = 'sigma-lm'
$RequiredFiles = 'requirements.txt', 'sigma.pyw', 'logo.ico'
$DefaultSourceCommit = '1974e89dfd5b756c11180ee22cadec90c22b2293'
$DefaultSourceSha256 = '18fe4825e5568a157d223eee147e4019067c636095c5797d1e80ebea60914107'
$CoreModules   = 'PySide6', 'sympy', 'cryptography', 'numpy', 'psutil', 'pygments', 'ddgs', 'tokenizers', 'onnxruntime'
$LlamaRelease  = 'b13523'
$LlamaAsset    = "llama-$LlamaRelease-bin-win-cpu-x64.zip"
$LlamaUrl      = "https://github.com/ggml-org/llama.cpp/releases/download/$LlamaRelease/$LlamaAsset"
$LlamaSha256   = '73b79955ad6f384718c9456752e745209f7ddf0fd1600aa29d550a12301aa43e'
$ChoiceFile    = 'choisi.txt'
$Models        = @(
    @{
        Key    = 'gemma-3-1b-it'
        Name   = 'gemma-3-1b-it Q4_K_M'
        File   = 'gemma-3-1b-it-Q4_K_M.gguf'
        Size   = 'about 800 MB'
        Url    = 'https://huggingface.co/unsloth/gemma-3-1b-it-GGUF/resolve/main/gemma-3-1b-it-Q4_K_M.gguf'
        Sha256 = '8270790f3ab69fdfe860b7b64008d9a19986d8df7e407bb018184caa08798ebd'
        Note   = 'recommended'
    },
    @{
        Key    = 'qwen3-1.7b'
        Name   = 'Qwen3-1.7B Q4_K_M'
        File   = 'Qwen3-1.7B-Q4_K_M.gguf'
        Size   = 'about 1.1 GB'
        Url    = 'https://huggingface.co/unsloth/Qwen3-1.7B-GGUF/resolve/main/Qwen3-1.7B-Q4_K_M.gguf'
        Sha256 = 'b139949c5bd74937ad8ed8c8cf3d9ffb1e99c866c823204dc42c0d91fa181897'
        Note   = ''
    },
    @{
        Key    = 'gemma-3-4b-it'
        Name   = 'gemma-3-4b-it Q4_K_M'
        File   = 'gemma-3-4b-it-Q4_K_M.gguf'
        Size   = 'about 2.5 GB'
        Url    = 'https://huggingface.co/unsloth/gemma-3-4b-it-GGUF/resolve/main/gemma-3-4b-it-Q4_K_M.gguf'
        Sha256 = '04a43a22e8d2003deda5acc262f68ec1005fa76c735a9962a8c77042a74a7d19'
        Note   = ''
    },
    @{
        Key    = 'qwen3-4b'
        Name   = 'Qwen3-4B Q4_K_M'
        File   = 'Qwen3-4B-Q4_K_M.gguf'
        Size   = 'about 2.5 GB'
        Url    = 'https://huggingface.co/unsloth/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q4_K_M.gguf'
        Sha256 = 'f6f851777709861056efcdad3af01da38b31223a3ba26e61a4f8bf3a2195813a'
        Note   = ''
    },
    @{
        Key    = 'ling-3.0-tiny'
        Name   = 'Ling-3.0-tiny Q4_K_M'
        File   = 'Ling-3.0-tiny-Q4_K_M.gguf'
        Size   = 'about 4.8 GB'
        Url    = 'https://huggingface.co/inclusionAI/Ling-3.0-tiny-GGUF/resolve/main/Ling-3.0-tiny-Q4_K_M.gguf'
        Sha256 = '246d67d45f5b0c7447ca0ce0bdb8b46b8a47b593c5068635dc16422c051d7be9'
        Note   = 'experts, Swap-MoE'
    }
)

# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------

function Write-Step([string]$Message) {
    Write-Host ''
    Write-Host " [>] $Message" -ForegroundColor Cyan
}

function Write-Done([string]$Message) {
    Write-Host " [v] $Message" -ForegroundColor Green
}

function Write-Note([string]$Message) {
    Write-Host "     $Message" -ForegroundColor DarkGray
}

function Write-Header {
    Clear-Host
    Write-Host ''
    Write-Host "    ███████╗██╗ ██████╗ ███╗   ███╗ █████╗ " -ForegroundColor Cyan
    Write-Host "    ██╔════╝██║██╔════╝ ████╗ ████║██╔══██╗" -ForegroundColor Cyan
    Write-Host "    ███████╗██║██║  ███╗██╔████╔██║███████║" -ForegroundColor Cyan
    Write-Host "    ╚════██║██║██║   ██║██║╚██╔╝██║██╔══██║" -ForegroundColor Cyan
    Write-Host "    ███████║██║╚██████╔╝██║ ╚═╝ ██║██║  ██║" -ForegroundColor Cyan
    Write-Host "    ╚══════╝╚═╝ ╚═════╝ ╚═╝     ╚═╝╚═╝  ╚═╝" -ForegroundColor Cyan
    Write-Host ''
    Write-Host "           INSTALLATION DE SIGMA" -ForegroundColor Gray
    Write-Host "    ---------------------------------------" -ForegroundColor DarkGray
    Write-Host ''
}

function Invoke-Checked {
    param(
        [Parameter(Mandatory)][string]$File,
        [string[]]$Arguments = @(),
        [Parameter(Mandatory)][string]$ErrorMessage
    )
    & $File @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw $ErrorMessage
    }
}

# ---------------------------------------------------------------------------
# Source and download
# ---------------------------------------------------------------------------

function Test-LocalSource {
    return [bool]($PSScriptRoot -and (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'sigma.pyw')))
}

function Save-Repository {
    param([Parameter(Mandatory)][string]$Destination)

    $ref = if ($Commit) { $Commit } else { $Branch }
    $zipUrl     = "https://github.com/$RepoOwner/$RepoName/archive/$ref.zip"
    $workDir    = Join-Path ([IO.Path]::GetTempPath()) ('sigma-' + [guid]::NewGuid().ToString('N'))
    $zipPath    = Join-Path $workDir 'sigma.zip'
    $extractDir = Join-Path $workDir 'extract'
    $expected   = $ArchiveSha256
    if (-not $expected -and $Commit -eq $DefaultSourceCommit) {
        $expected = $DefaultSourceSha256
    }
    if (-not $expected) {
        throw 'ArchiveSha256 is required for a custom source. Refusing to install an unverified archive.'
    }

    New-Item -ItemType Directory -Force -Path $extractDir | Out-Null
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Write-Step "Downloading $RepoOwner/$RepoName (source: $ref)..."
        try {
            Invoke-WebRequest -Uri $zipUrl -OutFile $zipPath -UseBasicParsing -TimeoutSec 300
        } catch {
            throw "Download failed. Check your Internet connection or proxy. ($($_.Exception.Message))"
        }
        $hash = (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($hash -ne $expected.ToLowerInvariant()) {
            throw "Checksum mismatch for source archive. Expected $expected, got $hash."
        }
        Write-Done 'Source archive checksum verified'
        Expand-Archive -LiteralPath $zipPath -DestinationPath $extractDir -Force
        $root = Get-ChildItem -LiteralPath $extractDir -Directory | Select-Object -First 1
        if (-not $root) {
            throw 'The downloaded archive is empty or invalid.'
        }
        New-Item -ItemType Directory -Force -Path $Destination | Out-Null
        Copy-Item -Path (Join-Path $root.FullName '*') -Destination $Destination -Recurse -Force
        Write-Done "Files copied to $Destination"
    } finally {
        Remove-Item -LiteralPath $workDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}

function Save-VerifiedDownload {
    param(
        [Parameter(Mandatory)][string]$Url,
        [Parameter(Mandatory)][string]$Destination,
        [Parameter(Mandatory)][string]$Sha256,
        [Parameter(Mandatory)][string]$Label
    )

    $part = "$Destination.part"
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Write-Step "Downloading $Label (this can take a few minutes)..."
    try {
        Invoke-WebRequest -Uri $Url -OutFile $part -UseBasicParsing -TimeoutSec 1800
    } catch {
        Remove-Item -LiteralPath $part -Force -ErrorAction SilentlyContinue
        throw "Download failed. Check your Internet connection or proxy. ($($_.Exception.Message))"
    }
    $hash = (Get-FileHash -LiteralPath $part -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($hash -ne $Sha256.ToLowerInvariant()) {
        Remove-Item -LiteralPath $part -Force -ErrorAction SilentlyContinue
        throw "Checksum mismatch for $Label."
    }
    Move-Item -LiteralPath $part -Destination $Destination -Force
    Write-Done "$Label downloaded"
}

function Select-LocalModel {
    param(
        [Parameter(Mandatory)][string]$Directory,
        [string]$Choice = ''
    )

    $choicePath = Join-Path (Join-Path $Directory 'modeles') $ChoiceFile
    $defaultIndex = 0
    if (Test-Path -LiteralPath $choicePath) {
        $previous = (Get-Content -LiteralPath $choicePath -Encoding ASCII | Select-Object -First 1).Trim()
        for ($i = 0; $i -lt $Models.Count; $i++) {
            if ($Models[$i].File -eq $previous) {
                $defaultIndex = $i
            }
        }
    }

    if ($Choice) {
        if ($Choice -match '^\d+$') {
            $number = [int]$Choice
            if ($number -ge 1 -and $number -le $Models.Count) {
                return $Models[$number - 1]
            }
        } else {
            foreach ($spec in $Models) {
                if ($spec.Key -eq $Choice -or $spec.File -eq $Choice -or $spec.Name -eq $Choice) {
                    return $spec
                }
            }
        }
        throw "Unknown model '$Choice'. Use a number from 1 to $($Models.Count) or a model name."
    }

    if (-not [Environment]::UserInteractive) {
        return $Models[$defaultIndex]
    }

    Write-Host ''
    Write-Host 'Local model to download:' -ForegroundColor Cyan
    for ($i = 0; $i -lt $Models.Count; $i++) {
        $spec = $Models[$i]
        $suffix = if ($spec.Note) { " - $($spec.Note)" } else { '' }
        Write-Host ("  {0}) {1} ({2}){3}" -f ($i + 1), $spec.Name, $spec.Size, $suffix)
    }
    while ($true) {
        $answer = Read-Host ("Model number or name [{0}]" -f ($defaultIndex + 1))
        if (-not $answer) {
            return $Models[$defaultIndex]
        }
        try {
            return Select-LocalModel -Directory $Directory -Choice $answer.Trim()
        } catch {
            Write-Host "    $($_.Exception.Message)" -ForegroundColor Yellow
        }
    }
}

function Install-LlamaCpp {
    param(
        [Parameter(Mandatory)][string]$Directory
    )

    $llamaDir  = Join-Path $Directory 'llama'
    $exePath   = Join-Path $llamaDir 'llama-server.exe'

    if (Test-Path -LiteralPath $exePath) {
        Write-Done 'llama.cpp already installed'
    } else {
        $workDir = Join-Path ([IO.Path]::GetTempPath()) ('sigma-llama-' + [guid]::NewGuid().ToString('N'))
        try {
            New-Item -ItemType Directory -Force -Path $workDir | Out-Null
            $zipPath = Join-Path $workDir $LlamaAsset
            Save-VerifiedDownload -Url $LlamaUrl -Destination $zipPath -Sha256 $LlamaSha256 -Label "llama.cpp $LlamaRelease"
            Expand-Archive -LiteralPath $zipPath -DestinationPath $llamaDir -Force
        } finally {
            Remove-Item -LiteralPath $workDir -Recurse -Force -ErrorAction SilentlyContinue
        }
        if (-not (Test-Path -LiteralPath $exePath)) {
            throw 'llama-server.exe is missing from the llama.cpp archive.'
        }
        Write-Done "llama.cpp installed in $llamaDir"
    }
}

function Install-LocalModel {
    param(
        [Parameter(Mandatory)][string]$Directory,
        [Parameter(Mandatory)][hashtable]$ModelSpec
    )

    $modelDir  = Join-Path $Directory 'modeles'
    $modelPath = Join-Path $modelDir $ModelSpec.File

    if (Test-Path -LiteralPath $modelPath) {
        Write-Done "Model already present: $($ModelSpec.File)"
    } else {
        New-Item -ItemType Directory -Force -Path $modelDir | Out-Null
        Save-VerifiedDownload -Url $ModelSpec.Url -Destination $modelPath -Sha256 $ModelSpec.Sha256 -Label "model $($ModelSpec.Name) ($($ModelSpec.Size))"
    }
    Set-Content -LiteralPath (Join-Path $modelDir $ChoiceFile) -Value $ModelSpec.File -Encoding ASCII
    Write-Done "Selected local model: $($ModelSpec.Name)"
}

function Assert-RequiredFiles {
    param([Parameter(Mandatory)][string]$Directory)

    $missing = @($RequiredFiles | Where-Object { -not (Test-Path -LiteralPath (Join-Path $Directory $_)) })
    if ($missing.Count -gt 0) {
        throw "Missing file(s): $($missing -join ', '). Run the installer again."
    }
    Write-Done 'Required files found'
}

# ---------------------------------------------------------------------------
# Python and virtual environment
# ---------------------------------------------------------------------------

function Test-Python312 {
    param(
        [Parameter(Mandatory)][string]$Exe,
        [string[]]$Prefix = @()
    )
    try {
        & $Exe @Prefix -c 'import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 12) else 1)' *> $null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

function Find-Python312 {
    $candidates = @(
        @{ Exe = 'py';     Prefix = @('-3.12') },
        @{ Exe = 'python'; Prefix = @() }
    )

    foreach ($candidate in $candidates) {
        if (Get-Command $candidate.Exe -ErrorAction SilentlyContinue) {
            if (Test-Python312 -Exe $candidate.Exe -Prefix $candidate.Prefix) {
                return $candidate
            }
        }
    }
    throw 'Python 3.12 is required. Install it from https://www.python.org/downloads/windows/ and tick "Add python.exe to PATH".'
}

function Initialize-Venv {
    param(
        [Parameter(Mandatory)][hashtable]$Python,
        [Parameter(Mandatory)][string]$Directory
    )

    $venvDir    = Join-Path $Directory '.venv'
    $venvPython = Join-Path $venvDir 'Scripts\python.exe'

    if ((Test-Path -LiteralPath $venvPython) -and -not (Test-Python312 -Exe $venvPython)) {
        Write-Note 'The existing .venv uses another Python version. Recreating it.'
        Remove-Item -LiteralPath $venvDir -Recurse -Force
    }

    if (-not (Test-Path -LiteralPath $venvPython)) {
        Write-Step 'Creating virtual environment (.venv)...'
        Invoke-Checked -File $Python.Exe -Arguments (@($Python.Prefix) + @('-m', 'venv', $venvDir)) `
            -ErrorMessage 'Could not create the .venv environment.'
    }

    Write-Done '.venv ready'
    return $venvPython
}

function Install-Dependencies {
    param(
        [Parameter(Mandatory)][string]$VenvPython,
        [Parameter(Mandatory)][string]$Directory
    )

    Write-Step 'Installing dependencies (this can take a few minutes)...'

    Invoke-Checked -File $VenvPython -Arguments @('-m', 'pip', 'install', '--upgrade', 'pip', '--disable-pip-version-check', '--quiet') `
        -ErrorMessage 'Could not upgrade pip. Check your Internet connection or proxy.'
    $lockFile = Join-Path $Directory 'requirements.lock'
    if ($Locked -and (Test-Path -LiteralPath $lockFile)) {
        # Opt-in (-Locked): exact versions and SHA-256 hashes, wheels only (Windows x64, Python 3.12).
        Invoke-Checked -File $VenvPython -Arguments @('-m', 'pip', 'install', '--disable-pip-version-check', '--require-hashes', '--only-binary=:all:', '-r', $lockFile) `
            -ErrorMessage 'Locked dependency installation failed. Run without -Locked to use requirements.txt.'
    }
    else {
        Invoke-Checked -File $VenvPython -Arguments @('-m', 'pip', 'install', '--disable-pip-version-check', '-r', (Join-Path $Directory 'requirements.txt')) `
            -ErrorMessage 'Dependency installation failed. Check your connection, proxy, or permissions.'
    }

    Write-Done 'Dependencies installed'
}

function Test-CoreModules {
    param([Parameter(Mandatory)][string]$VenvPython)

    Write-Step 'Checking core modules...'
    Invoke-Checked -File $VenvPython -Arguments @('-c', ('import ' + ($CoreModules -join ', '))) `
        -ErrorMessage 'A core module could not be imported. Run the installer again and check installation.log.'
    Write-Done 'Core modules import correctly'
}

# ---------------------------------------------------------------------------
# Desktop shortcut
# ---------------------------------------------------------------------------

function New-DesktopShortcut {
    param(
        [Parameter(Mandatory)][string]$VenvPython,
        [Parameter(Mandatory)][string]$Directory
    )

    $pythonw = Join-Path (Split-Path -Parent $VenvPython) 'pythonw.exe'
    if (-not (Test-Path -LiteralPath $pythonw)) {
        throw 'pythonw.exe is missing from .venv.'
    }

    $desktop = [Environment]::GetFolderPath('Desktop')
    $lnkPath = Join-Path $desktop "$AppName.lnk"

    $shell = New-Object -ComObject WScript.Shell
    try {
        $shortcut = $shell.CreateShortcut($lnkPath)
        $shortcut.TargetPath       = $pythonw
        $shortcut.Arguments        = '"' + (Join-Path $Directory 'sigma.pyw') + '"'
        $shortcut.WorkingDirectory = $Directory
        $shortcut.IconLocation     = Join-Path $Directory 'logo.ico'
        $shortcut.Description      = $AppName
        $shortcut.Save()
    } finally {
        [Runtime.InteropServices.Marshal]::ReleaseComObject($shell) | Out-Null
    }

    if (-not (Test-Path -LiteralPath $lnkPath)) {
        throw "Could not create the desktop shortcut: $lnkPath"
    }

    Write-Done "Desktop shortcut created: $AppName.lnk"
    return $lnkPath
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

$isLocalSource = Test-LocalSource
$targetDir = if ($InstallDir) {
    [IO.Path]::GetFullPath($InstallDir)
} elseif ($isLocalSource) {
    $PSScriptRoot
} else {
    Join-Path $env:LOCALAPPDATA $AppName
}

New-Item -ItemType Directory -Force -Path $targetDir | Out-Null
$logPath = Join-Path $targetDir 'installation.log'
$transcriptStarted = $false
$exitCode = 1

try {
    Start-Transcript -Path $logPath -Force | Out-Null
    $transcriptStarted = $true

    Write-Header
    Write-Note "Dossier cible : $targetDir"

    if (-not $isLocalSource) {
        Save-Repository -Destination $targetDir
    }

    Assert-RequiredFiles -Directory $targetDir
    Set-Location -LiteralPath $targetDir

    Write-Step 'Locating Python 3.12...'
    $python  = Find-Python312
    $pyArgs  = @($python.Prefix)
    $version = & $python.Exe @pyArgs -c 'import platform; print(platform.python_version())'
    Write-Done "Python $version found ($($python.Exe))"

    $venvPython = Initialize-Venv -Python $python -Directory $targetDir
    Install-Dependencies -VenvPython $venvPython -Directory $targetDir
    Test-CoreModules -VenvPython $venvPython

    $chosenModel = $null
    if ($SkipModel -or -not $Model) {
        Write-Note 'Local AI is optional: llama.cpp and GGUF models are not downloaded during installation.'
        Write-Note 'Colab (Gemma 4 26B) and NVIDIA NIM work right away; Sigma can download the offline pack later.'
    } else {
        try {
            Install-LlamaCpp -Directory $targetDir
        } catch {
            Write-Host "    [Warning] $($_.Exception.Message)" -ForegroundColor Yellow
            Write-Note 'Sigma can still use a local server already running at http://127.0.0.1:1234.'
        }
        $chosenModel = Select-LocalModel -Directory $targetDir -Choice $Model
        try {
            Install-LocalModel -Directory $targetDir -ModelSpec $chosenModel
        } catch {
            Write-Host "    [Warning] $($_.Exception.Message)" -ForegroundColor Yellow
        }
    }
    $selectedFile = ''
    $choicePath = Join-Path $targetDir "modeles\$ChoiceFile"
    if (Test-Path -LiteralPath $choicePath) {
        $selectedFile = (Get-Content -LiteralPath $choicePath -Encoding ASCII | Select-Object -First 1).Trim()
    }
    $localModelReady = (Test-Path -LiteralPath (Join-Path $targetDir 'llama\llama-server.exe')) -and
                      [bool]$selectedFile -and
                      (Test-Path -LiteralPath (Join-Path $targetDir "modeles\$selectedFile"))

    $shortcut = New-DesktopShortcut -VenvPython $venvPython -Directory $targetDir

    Write-Host ''
    Write-Host 'Installation complete.' -ForegroundColor Green
    if ($localModelReady) {
        Write-Host "Sigma starts the local model ($selectedFile) by itself and keeps it running after exit."
    } elseif (Test-Path -LiteralPath (Join-Path $targetDir 'llama\llama-server.exe')) {
        Write-Host 'No local model yet: at first launch Sigma asks which model you want and downloads it.'
    } else {
        Write-Host 'Local model not installed. Sigma needs a local server at http://127.0.0.1:1234, or run the installer again.'
    }

    if (-not $NoLaunch -and [Environment]::UserInteractive) {
        $answer = Read-Host 'Launch Sigma now? (Y/N)'
        if ($answer -match '^(y|yes|o|oui)$') {
            Start-Process -FilePath $shortcut
        }
    }

    $exitCode = 0
} catch {
    Write-Host ''
    Write-Host "Installation failed: $($_.Exception.Message)" -ForegroundColor Red
    Write-Note "Log: $logPath"
    $exitCode = 1
} finally {
    if ($transcriptStarted) {
        try { Stop-Transcript | Out-Null } catch { }
    }
}

if ($exitCode -ne 0 -and -not $NoPause -and [Environment]::UserInteractive) {
    Read-Host 'Press Enter to close' | Out-Null
}

exit $exitCode
