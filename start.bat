@echo off
REM ============================================================
REM  RYME AI - Windows Launcher (auto-diagnostic)
REM  Verifies the environment, repairs missing dependencies,
REM  then starts the local interface and opens the browser.
REM ============================================================
setlocal enabledelayedexpansion
cd /d "%~dp0"

REM ---------- 1. Check venv ----------
if not exist ".venv\Scripts\python.exe" (
    echo [RYME AI] Environment not installed. Running install.bat automatically...
    call "%~dp0install.bat"
    if not exist ".venv\Scripts\python.exe" (
        echo [RYME AI] Installation failed. Run INSTALLER_RYME_AI.bat and read the error.
        goto :erreur
    )
)

set "VENVPY=%~dp0.venv\Scripts\python.exe"

REM ---------- 2. Diagnostic de l'environnement ----------
echo [RYME AI] Checking environment...
"%VENVPY%" "%~dp0check_env.py"
set "ENV_OK=%ERRORLEVEL%"

if not "%ENV_OK%"=="0" (
    echo.
    echo [RYME AI] Repairing missing dependencies...
    echo [RYME AI] Installing from requirements.txt - please wait...
    "%VENVPY%" -m pip install --upgrade pip
    "%VENVPY%" -m pip install -r "%~dp0requirements.txt"
    if errorlevel 1 (
        echo [ERROR] Dependency repair failed.
        echo         - Check your internet connection.
        echo         - Try manually: "%VENVPY%" -m pip install -r requirements.txt
        goto :erreur
    )
    "%VENVPY%" "%~dp0check_env.py"
    set "ENV_OK=!ERRORLEVEL!"
    if not "!ENV_OK!"=="0" (
        echo [ERROR] Environment still not healthy after repair.
        goto :erreur
    )
    echo [RYME AI] Environment repaired successfully.
)

REM ---------- 2b. PyTorch sans CUDA alors qu'une carte NVIDIA est presente -> reparation ----------
"%VENVPY%" "%~dp0check_env.py" --cuda-fix-needed >nul 2>nul
if "%ERRORLEVEL%"=="3" (
    echo [RYME AI] PyTorch is the CPU-only build but an NVIDIA GPU is present. Installing the CUDA build...
    call "%~dp0fix_cuda.bat"
)

REM ---------- 2c. Anciennes versions de RYME AI : liste, confirmation, desinstallation (outils utiles conserves) ----------
if "%RYME_NO_CLEANUP%"=="1" goto :skip_cleanup
set "PYTHONPATH=%~dp0"
"%VENVPY%" -m ryme_ai.cleanup
:skip_cleanup

REM ---------- 3. Port libre ----------
set "PORT=7860"
netstat -ano | findstr /r /c:":%PORT% .*LISTENING" >nul 2>nul
if not errorlevel 1 (
    echo [RYME AI] Port %PORT% is already in use.
    echo         A previous RYME AI may still be running.
    echo         Try closing it, or use another port: set RYME_PORT=7861
    echo.
    set /p "CONTINUER=Continue anyway? (y/n): "
    if /i not "!CONTINUER!"=="y" goto :fin
)

REM ---------- 4. Launch ----------
echo.
echo [RYME AI] Starting local interface...
echo [RYME AI] Interface: http://127.0.0.1:%PORT%
echo.

set "PYTHONPATH=%~dp0"

REM Open browser automatically after a short delay
start "" /b cmd /c "timeout /t 4 /nobreak >nul && start http://127.0.0.1:%PORT%"

"%VENVPY%" -m ryme_ai serve

if errorlevel 1 (
    echo.
    echo [ERROR] RYME AI failed to start. See the error above.
    echo         Common fixes:
    echo         - Re-run install.bat to reinstall dependencies
    echo         - Check port %PORT% is free
    echo         - Restart your computer if the GPU driver is unstable
    goto :erreur
)

echo.
echo [RYME AI] Server stopped.

:fin
endlocal
exit /b 0

:erreur
echo.
echo ============================================================
echo  RYME AI could not start. Follow the fixes above.
echo ============================================================
pause
endlocal
exit /b 1
