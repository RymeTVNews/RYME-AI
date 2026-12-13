@echo off
title Installation de RYME AI COMPACT (30 Go maximum)
cd /d "%~dp0"
echo.
echo  Installation de RYME AI COMPACT (carte NVIDIA, 30 Go maximum sur le disque).
echo  Images par IA, retouche, films en images animees avec voix et sous-titres.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -Compact %*
echo.
pause
