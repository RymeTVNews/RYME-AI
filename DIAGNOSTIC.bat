@echo off
title Diagnostic RYME AI
cd /d "%~dp0"
echo.
echo  === Diagnostic de RYME AI (carte graphique / moteur) ===
echo.
echo  [1] Carte graphique et pilote NVIDIA :
where nvidia-smi >nul 2>&1 && (nvidia-smi --query-gpu=name,driver_version,memory.total,memory.used --format=csv) || echo   nvidia-smi introuvable : pilote NVIDIA absent. Lancez INSTALLER_RYME_AI.bat
echo.
echo  [2] Espace disque :
powershell -NoProfile -Command "$d=(Get-Item '%~dp0').PSDrive; Write-Host ('   Libre sur ' + $d.Name + ': ' + [math]::Round($d.Free/1GB) + ' Go')"
echo.
echo  [3] Moteur et modeles (test de bout en bout, 1 a 2 minutes) :
if not exist ".venv\Scripts\python.exe" echo   RYME AI n'est pas installe. Lancez INSTALLER_RYME_AI.bat & goto fin
".venv\Scripts\python.exe" -m ryme.media.diag_cli --test
echo.
echo  Si le probleme continue, envoyez-moi le texte ci-dessus.
echo  Pour tout reparer : lancez INSTALLER_REPARER.bat
:fin
echo.
pause
