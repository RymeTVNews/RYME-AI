@echo off
title Reparation de RYME AI
cd /d "%~dp0"
echo.
echo  Reparation de RYME AI : pilote NVIDIA, composants Windows, PyTorch reinstalle, modeles incomplets retelecharges.
echo  Vos images et videos creees sont conservees.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -Reparer %*
echo.
pause
