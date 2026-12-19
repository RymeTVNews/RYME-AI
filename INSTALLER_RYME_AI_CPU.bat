@echo off
title Installation de RYME AI CPU
cd /d "%~dp0"
echo.
echo  Installation de RYME AI CPU (PC sans carte NVIDIA) : plus lent, images et films en images animees.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -Cpu %*
echo.
pause
