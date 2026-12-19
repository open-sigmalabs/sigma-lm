@echo off
rem Installe Sigma dans un environnement a part et cree un raccourci sur le Bureau.
setlocal
cd /d "%~dp0"

py -3.12 -c "" >nul 2>&1
if errorlevel 1 (
  echo Python 3.12 est requis : https://www.python.org/downloads/windows/
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" py -3.12 -m venv .venv
if errorlevel 1 goto echec
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto echec

set "SIGMA_DIR=%~dp0"
powershell -NoProfile -Command "$d=$env:SIGMA_DIR; $s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Sigma.lnk'); $s.TargetPath=$d+'.venv\Scripts\pythonw.exe'; $s.Arguments='\"'+$d+'sigma.pyw\"'; $s.WorkingDirectory=$d; $s.IconLocation=$d+'logo.ico'; $s.Save()"
if errorlevel 1 goto echec

echo.
echo Installation terminee. Demarre LM Studio avec gemma-3-1b-it, puis ouvre "Sigma" sur le Bureau.
pause
exit /b 0

:echec
echo.
echo L'installation a echoue : copie le message ci-dessus.
pause
exit /b 1
