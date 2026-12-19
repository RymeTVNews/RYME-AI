@echo off
title Installation de RYME AI COMPACT
cd /d "%~dp0"
echo.
echo  Installation de RYME AI COMPACT : sans video IA (films en images animees), moins de place.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -SansVideo %*
echo.
pause
