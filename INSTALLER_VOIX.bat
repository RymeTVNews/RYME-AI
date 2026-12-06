@echo off
title Installation de la voix clonee (RYME AI)
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0voix\install_voix.ps1"
