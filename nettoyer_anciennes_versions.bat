@echo off
chcp 65001 >nul
title RYME AI - Nettoyage des anciennes versions
cd /d "%~dp0"
set "PYTHONPATH=%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo RYME AI n'est pas encore installe. Lancez INSTALLER_RYME_AI.bat d'abord.
    pause
    exit /b 1
)
echo.
echo  Recherche des anciennes versions de RYME AI (LITE, Compact, CPU, ComfyUI...)
echo  Python, Git, FFmpeg, Ollama et le pilote NVIDIA sont conserves.
echo.
".venv\Scripts\python.exe" -m ryme_ai.cleanup --reask
echo.
pause
