@echo off
chcp 65001 >nul
title Narration du film (voix clonee)
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" echo Lancez d'abord INSTALLER_RYME_AI.bat & pause & exit /b 1
if not exist ".venv-voix\Scripts\python.exe" echo Lancez d'abord INSTALLER_VOIX.bat & pause & exit /b 1
".venv\Scripts\python.exe" voix\narrer.py %*
echo.
if exist "voix\narration_film.wav" start "" explorer /select,"%~dp0voix\narration_film.wav"
pause
