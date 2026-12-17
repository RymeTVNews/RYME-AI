@echo off
setlocal enabledelayedexpansion
title RYME AI - Installer (GPU)

cd /d "%~dp0"

echo ============================================================
echo   RYME AI - Full Installer (GPU / Carte graphique)
echo ============================================================
echo   This installs PyTorch + AnimateDiff (Stable Diffusion)
echo   for video generation on GPU. First install is large
echo   (~2-4 GB) and may take 10-20 minutes.
echo ============================================================
echo.

REM ---------- 1. Find Python ----------
echo [RYME AI] Searching for Python...
set "PYCMD="

py --version >nul 2>&1
if not errorlevel 1 (
    set "PYCMD=py"
    goto :python_ok
)

python --version >nul 2>&1
if not errorlevel 1 (
    set "PYCMD=python"
    goto :python_ok
)

python3 --version >nul 2>&1
if not errorlevel 1 (
    set "PYCMD=python3"
    goto :python_ok
)

echo [RYME AI] Python not found. Installing via winget...
powershell -NoProfile -ExecutionPolicy Bypass -Command "winget install --id Python.Python.3.12 -e --accept-source-agreements --accept-package-agreements"

if errorlevel 1 (
    echo.
    echo [ERROR] Could not install Python automatically.
    echo Install Python 3 manually from: https://python.org/downloads/windows
    echo Then run this install.bat again.
    goto :erreur
)

set "PATH=%PATH%;%LOCALAPPDATA%\Programs\Python;%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%ProgramFiles%\Python312;%ProgramFiles%\Python312\Scripts"

py --version >nul 2>&1
if not errorlevel 1 (
    set "PYCMD=py"
    goto :python_ok
)
python --version >nul 2>&1
if not errorlevel 1 (
    set "PYCMD=python"
    goto :python_ok
)
python3 --version >nul 2>&1
if not errorlevel 1 (
    set "PYCMD=python3"
    goto :python_ok
)

echo [ERROR] Python still not found after installation.
echo Install Python 3 manually and run install.bat again.
goto :erreur

:python_ok
echo [RYME AI] Python found: %PYCMD%
%PYCMD% --version
echo.

REM ---------- 2. GPU / CUDA setup (RTX 3080 Ti) ----------
if exist "setup_gpu.ps1" (
    echo.
    echo [RYME AI] Checking / installing NVIDIA driver (GPU setup)...
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_gpu.ps1"
    if errorlevel 1 (
        echo [RYME AI] GPU setup did not complete. You can continue, but
        echo   the GPU may not be available. Install the NVIDIA driver
        echo   manually, then re-run install.bat.
    )
)

REM ---------- 3. Create venv ----------
if exist ".venv\Scripts\python.exe" (
    echo [RYME AI] Virtual environment already created.
) else (
    echo [RYME AI] Creating virtual environment...
    %PYCMD% -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        goto :erreur
    )
)

set "VENVPY=%~dp0.venv\Scripts\python.exe"

REM ---------- 4. Install dependencies (torch + diffusers = large) ----------
echo [RYME AI] Upgrading pip...
"%VENVPY%" -m pip install --upgrade pip

if not exist "requirements.txt" (
    echo [ERROR] requirements.txt not found in %~dp0
    goto :erreur
)

REM IMPORTANT : le torch de PyPI sur Windows est la version SANS CUDA (processeur seulement).
REM On installe d'abord la version CUDA 12.6 (compatible RTX 3080 Ti, pilote NVIDIA 528 ou plus).
echo.
echo [RYME AI] Installing PyTorch with CUDA support (large download, ~2.5 GB)...
"%VENVPY%" -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
if errorlevel 1 (
    echo [WARN] PyTorch CUDA download failed - retrying once...
    "%VENVPY%" -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
    if errorlevel 1 (
        echo [ERROR] Could not install PyTorch CUDA. Check your internet connection and run install.bat again.
        goto :erreur
    )
)

echo.
echo [RYME AI] Installing dependencies (AnimateDiff, audio, PDF...)...
echo   First install downloads ~2-4 GB. Please wait, do not close this window.
"%VENVPY%" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Dependency installation failed. Check your internet connection.
    echo   If PyTorch download failed, try again or install it manually.
    goto :erreur
)

REM ---------- 5. Check environment ----------
echo.
echo [RYME AI] Checking environment...
"%VENVPY%" "%~dp0check_env.py"
if errorlevel 1 (
    echo.
    echo [RYME AI] Some required dependencies are missing.
    echo [RYME AI] Re-running installation to fix...
    "%VENVPY%" -m pip install -r "%~dp0requirements.txt"
    if errorlevel 1 (
        echo [ERROR] Dependency installation still failing. Check internet connection.
        goto :erreur
    )
    "%VENVPY%" "%~dp0check_env.py"
    if errorlevel 1 (
        echo [ERROR] Environment still not healthy.
        echo         - Check that pip works: "%VENVPY%" -m pip --version
        echo         - Try: "%VENVPY%" -m pip install -r requirements.txt --retries 5
        goto :erreur
    )
)

REM ---------- 5b. Check GPU / CUDA ----------
echo.
echo [RYME AI] Checking GPU / CUDA availability...
"%VENVPY%" -c "import torch; print('PyTorch:', torch.__version__); print('CUDA available:', torch.cuda.is_available()); print('GPU:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'none (CPU only)')" 2>nul
if errorlevel 1 (
    echo [RYME AI] Note: PyTorch check incomplete. The app will detect GPU at runtime.
)

REM ---------- 6. Launch RYME AI ----------
echo.
echo ============================================================
echo   All ready!
echo   Starting RYME AI interface...
echo   Open your browser at http://127.0.0.1:7860
echo   (Tip: install Ollama from https://ollama.com for chat, optional)
echo ============================================================
echo.

set "PYTHONPATH=%~dp0"
"%VENVPY%" -m ryme_ai serve

echo.
echo [RYME AI] Server stopped.
pause
goto :fin

:erreur
echo.
echo ============================================================
echo   Installation incomplete. Follow the instructions above.
echo ============================================================
pause

:fin
endlocal
