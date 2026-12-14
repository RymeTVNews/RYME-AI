@echo off
title Installation de RYME AI PROCESSEUR (sans carte graphique)
cd /d "%~dp0"
echo.
echo  Installation de RYME AI - edition PROCESSEUR (PC sans carte NVIDIA).
echo  Images par IA (Stable Diffusion 1.5), retouche, films en images animees avec voix et sous-titres.
echo  Environ 17 Go sur le disque. Chaque image prend quelques minutes.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -Cpu %*
echo.
pause
