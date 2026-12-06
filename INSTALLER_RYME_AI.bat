@echo off
title Installation de RYME AI
cd /d "%~dp0"
echo.
echo  Installation de RYME AI (carte graphique NVIDIA) - ne fermez pas cette fenetre.
echo  Le telechargement des modeles est long (50 Go environ) : il reprend tout seul si vous relancez ce fichier.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
echo.
pause
