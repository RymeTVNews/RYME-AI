@echo off
chcp 65001 >nul
title Installation de RYME AI
cd /d "%~dp0"
echo.
echo  ===== Installation de RYME AI =====
echo  Dossier : %~dp0
echo.
rem Le zip doit etre EXTRAIT : lancer le fichier depuis l'interieur du zip ne fonctionne pas
echo "%~dp0" | findstr /i /c:"\Temp\" /c:"\AppData\Local\Temp" >nul
if not errorlevel 1 (
    echo  ERREUR : vous avez lance ce fichier depuis l'interieur du zip.
    echo  1. Fermez cette fenetre.
    echo  2. Clic droit sur RYME_AI.zip ^> "Extraire tout..." ^> choisissez un dossier ^(ex. D:\RYME_AI^).
    echo  3. Ouvrez le dossier extrait et relancez INSTALLER_RYME_AI.bat.
    echo.
    pause
    exit /b 1
)
if not exist "%~dp0install.bat" (
    echo  ERREUR : install.bat est introuvable dans ce dossier. Extrayez tout le zip.
    pause
    exit /b 1
)
echo  Etape 1/2 : carte graphique et pilote NVIDIA
if exist "%~dp0setup_gpu.ps1" powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_gpu.ps1"
echo.
echo  Etape 2/2 : installation de RYME AI (10 a 20 minutes, ne fermez pas la fenetre)
call "%~dp0install.bat"
echo.
echo  Fin du script. Si une erreur est affichee plus haut, copiez-la et envoyez-la moi.
pause
