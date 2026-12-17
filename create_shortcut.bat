@echo off
REM ============================================================
REM  RYME AI - Desktop Shortcut Creator (wrapper)
REM  Creates a desktop shortcut "RYME AI" that opens
REM  RYME AI directly with a single double-click.
REM ============================================================
cd /d "%~dp0"

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0create_shortcut.ps1"

echo.
pause
