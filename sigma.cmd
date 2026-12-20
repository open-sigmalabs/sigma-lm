@echo off
chcp 65001 >nul
rem Lance Sigma depuis ce dossier. Exemples : sigma --verif   |   sigma --sans-reseau
python "%~dp0sigma.pyw" %*
