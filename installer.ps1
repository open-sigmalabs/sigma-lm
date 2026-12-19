# Installe Sigma dans un environnement à part et crée un raccourci sur le Bureau.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

# Mode distant (irm ... | iex) : installe dans %LOCALAPPDATA%\Sigma
$origine = $PSScriptRoot
$distant = (-not $origine) -or (-not (Test-Path (Join-Path $origine 'sigma.pyw')))
$dossier = if ($distant) { Join-Path $env:LOCALAPPDATA 'Sigma' } else { $origine }
New-Item -ItemType Directory -Force -Path $dossier | Out-Null
Set-Location $dossier
$journal = Join-Path $dossier 'installation.log'
Start-Transcript -Path $journal -Force | Out-Null

function Ecrire($texte, $couleur = 'Gray') {
    Write-Host $texte -ForegroundColor $couleur
}

function Echouer($texte) {
    Write-Host ''
    Write-Host $texte -ForegroundColor Red
    Write-Host ''
    Write-Host "Journal : $journal" -ForegroundColor DarkGray
    try { Stop-Transcript | Out-Null } catch { }
    Read-Host 'Appuie sur Entrée pour fermer'
    exit 1
}

Write-Host ''
Write-Host '  Installation de Sigma' -ForegroundColor Cyan
Write-Host '  ---------------------' -ForegroundColor DarkCyan
Write-Host ''

# Téléchargement du dépôt si le script est lancé seul
if ($distant) {
    Ecrire 'Téléchargement de Sigma (dépôt GitHub)...' 'Cyan'
    try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }
    $zip = Join-Path $env:TEMP 'sigma-lm.zip'
    $extraction = Join-Path $env:TEMP ('sigma-lm-' + [guid]::NewGuid().ToString('N'))
    try {
        Invoke-WebRequest -Uri 'https://github.com/open-sigmalabs/sigma-lm/archive/refs/heads/main.zip' -OutFile $zip -UseBasicParsing
        Expand-Archive -Path $zip -DestinationPath $extraction -Force
    } catch {
        Echouer "Téléchargement impossible. Vérifie la connexion Internet."
    }
    $source = Get-ChildItem -Path $extraction -Directory | Select-Object -First 1
    if (-not $source) {
        Echouer "Archive de téléchargement invalide."
    }
    Copy-Item -Path (Join-Path $source.FullName '*') -Destination $dossier -Recurse -Force
    Remove-Item -Recurse -Force $extraction, $zip -ErrorAction SilentlyContinue
}

# Fichiers nécessaires
foreach ($fichier in 'requirements.txt', 'sigma.pyw', 'logo.ico') {
    if (-not (Test-Path (Join-Path $dossier $fichier))) {
        Echouer "Fichier manquant : $fichier. Relance l'installation."
    }
}

# Python 3.12 : d'abord le lanceur py, puis python
$pyExe = $null
$pyArgs = @()
try {
    & py -3.12 -c "" *> $null
    if ($LASTEXITCODE -eq 0) {
        $pyExe = 'py'
        $pyArgs = @('-3.12')
    }
} catch { }
if (-not $pyExe) {
    try {
        & python -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 12) else 1)" *> $null
        if ($LASTEXITCODE -eq 0) {
            $pyExe = 'python'
            $pyArgs = @()
        }
    } catch { }
}
if (-not $pyExe) {
    Echouer "Python 3.12 est requis : https://www.python.org/downloads/windows/ (coche « Add python.exe to PATH »)."
}
$version = & $pyExe @pyArgs -c "import sys; print('Python ' + '.'.join(map(str, sys.version_info[:3])))"
Ecrire "Python trouvé : $version" 'Green'

# Environnement .venv (recréé s'il utilise une autre version de Python)
$venv = Join-Path $dossier '.venv'
$venvPython = Join-Path $venv 'Scripts\python.exe'
$venvPythonw = Join-Path $venv 'Scripts\pythonw.exe'
if (Test-Path $venvPython) {
    & $venvPython -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 12) else 1)" *> $null
    if ($LASTEXITCODE -ne 0) {
        Ecrire 'Environnement .venv invalide (autre version de Python) : il est recréé.' 'Yellow'
        Remove-Item -Recurse -Force $venv
    }
}
if (-not (Test-Path $venvPython)) {
    Ecrire "Création de l'environnement .venv..." 'Cyan'
    & $pyExe @pyArgs -m venv $venv
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $venvPython)) {
        Echouer "Impossible de créer l'environnement .venv."
    }
}

# Dépendances
Ecrire 'Installation des dépendances (quelques minutes)...' 'Cyan'
& $venvPython -m pip install --upgrade pip --disable-pip-version-check --quiet
if ($LASTEXITCODE -ne 0) {
    Echouer "Impossible de mettre à jour pip. Vérifie la connexion Internet ou le proxy."
}
& $venvPython -m pip install --disable-pip-version-check -r requirements.txt
if ($LASTEXITCODE -ne 0) {
    Echouer "L'installation des dépendances a échoué. Vérifie la connexion Internet, le proxy ou les droits."
}

# Vérification des modules importants
Ecrire 'Vérification des modules...' 'Cyan'
& $venvPython -c "import PySide6, sympy, cryptography, numpy, psutil, pygments, ddgs, tokenizers, onnxruntime"
if ($LASTEXITCODE -ne 0) {
    Echouer "Un module n'a pas pu être importé. Relance le script ou consulte le journal."
}

# Raccourci sur le Bureau
$bureau = [Environment]::GetFolderPath('Desktop')
$lnk = Join-Path $bureau 'Sigma.lnk'
$shell = New-Object -ComObject WScript.Shell
$raccourci = $shell.CreateShortcut($lnk)
$raccourci.TargetPath = $venvPythonw
$raccourci.Arguments = '"' + (Join-Path $dossier 'sigma.pyw') + '"'
$raccourci.WorkingDirectory = $dossier
$raccourci.IconLocation = Join-Path $dossier 'logo.ico'
$raccourci.Description = 'Sigma'
$raccourci.Save()
if (-not (Test-Path $lnk)) {
    Echouer "Le raccourci Sigma n'a pas pu être créé sur le Bureau."
}

Write-Host ''
Write-Host 'Installation terminée.' -ForegroundColor Green
Write-Host "Raccourci créé sur le Bureau : Sigma"
Write-Host 'Démarre LM Studio avec le modèle gemma-3-1b-it (serveur local http://127.0.0.1:1234),'
Write-Host 'puis ouvre Sigma.'
Write-Host "Dossier : $dossier" -ForegroundColor DarkGray
Write-Host "Journal : $journal" -ForegroundColor DarkGray
Write-Host ''
$reponse = Read-Host 'Ouvrir Sigma maintenant ? (O/N)'
if ($reponse -match '^(o|oui|y|yes)$') {
    Start-Process $lnk
}
try { Stop-Transcript | Out-Null } catch { }
exit 0
