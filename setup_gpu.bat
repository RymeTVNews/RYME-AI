@echo off
REM ============================================================
REM  RYME AI - GPU / CUDA Setup wrapper (RTX 3080 Ti)
REM  Installs/updates the NVIDIA driver and verifies CUDA.
REM  Run this BEFORE install.bat, or install.bat will run it.
REM ============================================================
cd /d "%~dp0"

echo ============================================================
echo   RYME AI - GPU / CUDA Setup (RTX 3080 Ti, Windows 10)
echo ============================================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_gpu.ps1"

echo.
echo [RYME AI] GPU setup finished. If the driver was installed,
echo   continue with install.bat to install RYME AI.
echo.
pause
