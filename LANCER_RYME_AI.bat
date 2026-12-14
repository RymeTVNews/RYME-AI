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
rem ComfyUI : moteur de creation d'images et de videos (garde les modeles sur le disque, ne s'ouvre pas dans le navigateur)
if exist "ComfyUI_windows_portable\python_embeded\python.exe" start "ComfyUI (images et videos)" /min /d "%~dp0ComfyUI_windows_portable" python_embeded\python.exe -s ComfyUI\main.py --windows-standalone-build --disable-auto-launch --listen 127.0.0.1 --port 8188 %COMFY_EXTRA%
set "RYME_COMFY_DIR=%~dp0ComfyUI_windows_portable\ComfyUI"
rem Edition Compact : petit modele de texte
if exist "%~dp0compact.flag" (
  set /p RYME_MODEL=<"%~dp0compact.flag"
  call set "RYME_FAST_MODEL=%%RYME_MODEL%%"
)

timeout /t 4 >nul
if not defined RYME_PAGE set "RYME_PAGE=http://127.0.0.1:8000"
start "" cmd /c "timeout /t 6 >nul & start %RYME_PAGE%"
echo RYME AI demarre sur http://127.0.0.1:8000
".venv\Scripts\python.exe" -m uvicorn ryme.main:app --host 127.0.0.1 --port 8000
pause
