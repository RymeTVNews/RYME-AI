@echo off
title Diagnostic RYME AI
cd /d "%~dp0"
echo.
echo  === Diagnostic de RYME AI (carte graphique / ComfyUI) ===
echo.
echo  [1] Carte graphique et pilote NVIDIA :
where nvidia-smi >nul 2>&1 && (nvidia-smi --query-gpu=name,driver_version,memory.total,memory.used --format=csv) || echo   nvidia-smi introuvable : pilote NVIDIA absent. Lancez INSTALLER_RYME_AI.bat
echo.
echo  [2] Port 8188 (ComfyUI) :
netstat -ano | findstr ":8188 " | findstr LISTENING >nul && echo   ComfyUI ecoute sur le port 8188. || echo   Rien n'ecoute sur le port 8188 : ComfyUI n'est pas demarre. Lancez LANCER_RYME_AI.bat et attendez 2 minutes.
echo.
echo  [3] Espace disque :
for %%D in ("%~dp0.") do echo   Dossier : %%~fD
powershell -NoProfile -Command "$d=(Get-Item '%~dp0').PSDrive; Write-Host ('   Libre sur ' + $d.Name + ': ' + [math]::Round($d.Free/1GB) + ' Go')"
echo.
echo  [4] Moteur et modeles (test de bout en bout) :
if not exist ".venv\Scripts\python.exe" echo   RYME AI n'est pas installe. Lancez INSTALLER_RYME_AI.bat & goto fin
set "RYME_COMFY_DIR=%~dp0ComfyUI_windows_portable\ComfyUI"
if exist "%~dp0cpu.flag" set "RYME_CPU=1"
".venv\Scripts\python.exe" -m ryme.media.diag_cli --test
echo.
echo  Journal complet de ComfyUI : %~dp0logs\comfyui.log
echo  Si le probleme continue, envoyez-moi le texte ci-dessus (ou la fin du journal).
echo  Pour tout reparer : lancez INSTALLER_REPARER.bat
:fin
echo.
pause
