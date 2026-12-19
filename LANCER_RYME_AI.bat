@echo off
title RYME AI (serveur) - fermez cette fenetre pour arreter
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" echo Lancez d'abord INSTALLER_RYME_AI.bat & pause & exit /b 1

set "OLLAMA=ollama"
where ollama >nul 2>&1 || set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
"%OLLAMA%" list >nul 2>&1
if errorlevel 1 start "" /min "%OLLAMA%" serve

if exist "%~dp0cpu.flag" set "RYME_ENCODER=cpu"
if not exist "%~dp0logs" mkdir "%~dp0logs"
rem Le moteur d'images et de videos est integre : il se charge au premier clic sur Creer (10 a 30 secondes).
if exist "%~dp0compact.flag" (
  set /p RYME_MODEL=<"%~dp0compact.flag"
  call set "RYME_FAST_MODEL=%%RYME_MODEL%%"
)
if not defined RYME_PAGE set "RYME_PAGE=http://127.0.0.1:8000"
start "" cmd /c "timeout /t 6 >nul & start %RYME_PAGE%"
echo RYME AI demarre sur http://127.0.0.1:8000
".venv\Scripts\python.exe" -m uvicorn ryme.main:app --host 127.0.0.1 --port 8000
pause
