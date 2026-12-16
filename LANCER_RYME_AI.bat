@echo off
title RYME AI (serveur) - fermez cette fenetre pour arreter
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" echo Lancez d'abord INSTALLER_RYME_AI.bat & pause & exit /b 1

set "OLLAMA=ollama"
where ollama >nul 2>&1 || set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
"%OLLAMA%" list >nul 2>&1
if errorlevel 1 start "" /min "%OLLAMA%" serve

set "COMFY_EXTRA="
if exist "%~dp0cpu.flag" (
  set "COMFY_EXTRA=--cpu"
  set "RYME_CPU=1"
  set "RYME_ENCODER=cpu"
)
rem ComfyUI : moteur de creation d'images et de videos. Son journal est ecrit dans logs\comfyui.log (utile en cas d'erreur)
set "RYME_COMFY_DIR=%~dp0ComfyUI_windows_portable\ComfyUI"
if not exist "%~dp0logs" mkdir "%~dp0logs"
curl.exe -s -m 2 http://127.0.0.1:8188/system_stats >nul 2>&1
if not errorlevel 1 (
  echo ComfyUI est deja demarre.
  goto comfy_ok
)
if not exist "ComfyUI_windows_portable\python_embeded\python.exe" (
  echo ATTENTION : ComfyUI n'est pas installe. Lancez INSTALLER_RYME_AI.bat.
  goto comfy_ok
)
start "ComfyUI (images et videos)" /min /d "%~dp0ComfyUI_windows_portable" cmd /c "python_embeded\python.exe -s ComfyUI\main.py --windows-standalone-build --disable-auto-launch --listen 127.0.0.1 --port 8188 %COMFY_EXTRA% > ""%~dp0logs\comfyui.log"" 2>&1"
echo Demarrage de ComfyUI (1 a 2 minutes la premiere fois)...
set /a TRIES=0
:wait_comfy
curl.exe -s -m 2 http://127.0.0.1:8188/system_stats >nul 2>&1
if not errorlevel 1 goto comfy_up
set /a TRIES+=1
if %TRIES% GEQ 90 goto comfy_fail
timeout /t 2 >nul
goto wait_comfy
:comfy_fail
echo.
echo  ComfyUI ne repond pas apres 3 minutes. Dernieres lignes de son journal :
echo  ------------------------------------------------------------
powershell -NoProfile -Command "if (Test-Path '%~dp0logs\comfyui.log') { Get-Content '%~dp0logs\comfyui.log' -Tail 15 } else { 'Journal absent.' }"
echo  ------------------------------------------------------------
echo  Lancez DIAGNOSTIC.bat pour connaitre la cause. L'interface va quand meme s'ouvrir.
echo.
goto comfy_ok
:comfy_up
echo ComfyUI est pret.
:comfy_ok
rem Edition Compact : petit modele de texte
if exist "%~dp0compact.flag" (
  set /p RYME_MODEL=<"%~dp0compact.flag"
  call set "RYME_FAST_MODEL=%%RYME_MODEL%%"
)

if not defined RYME_PAGE set "RYME_PAGE=http://127.0.0.1:8000"
start "" cmd /c "timeout /t 6 >nul & start %RYME_PAGE%"
echo RYME AI demarre sur http://127.0.0.1:8000
".venv\Scripts\python.exe" -m uvicorn ryme.main:app --host 127.0.0.1 --port 8000
pause
