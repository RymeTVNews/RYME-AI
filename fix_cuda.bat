@echo off
REM Installe PyTorch avec CUDA 12.6 (carte NVIDIA) a la place de la version processeur.
cd /d "%~dp0"
set "VENVPY=%~dp0.venv\Scripts\python.exe"
if not exist "%VENVPY%" (
    echo RYME AI n'est pas installe. Lancez install.bat.
    pause
    exit /b 1
)
echo [RYME AI] Installation de PyTorch avec CUDA (environ 2.5 Go)...
"%VENVPY%" -m pip install --upgrade --force-reinstall torch torchvision --index-url https://download.pytorch.org/whl/cu126
if errorlevel 1 (
    echo [ERREUR] Echec. Verifiez la connexion internet puis relancez fix_cuda.bat
    pause
    exit /b 1
)
"%VENVPY%" -c "import torch; print('CUDA disponible :', torch.cuda.is_available()); print('Carte :', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'aucune')"
echo.
echo Si "CUDA disponible : False", redemarrez le PC apres l'installation du pilote NVIDIA (setup_gpu.bat).
exit /b 0
