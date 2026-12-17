@echo off
REM =============================================================
REM  RYME AI - Push to GitHub
REM  Pushes RYME AI FULL to your GitHub repository.
REM  - Option 1: GitHub CLI (gh) if installed and logged in
REM  - Option 2: Personal Access Token (PAT) - the script can
REM    also CREATE the repo on GitHub automatically for you.
REM  Run this script from inside the RYME AI folder.
REM =============================================================
setlocal EnableExtensions

set "REPO_NAME=ryme-ai"
set "BRANCH=main"

REM ---------- 1. Check git ----------
where git >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Git is not installed.
    echo         Download Git from https://git-scm.com and install it,
    echo         then run this script again.
    goto :fin
)
echo [RYME AI] Git found.

REM ---------- 2. Username ----------
set /p "GITHUB_USER=Enter your GitHub username: "
if "%GITHUB_USER%"=="" (
    echo [ERROR] No username provided.
    goto :fin
)
set "REMOTE_URL=https://github.com/%GITHUB_USER%/%REPO_NAME%.git"

REM ---------- 3. Remote ----------
git remote -q | findstr /i "github" >nul
if not errorlevel 1 (
    echo [RYME AI] Updating existing GitHub remote...
    git remote set-url origin %REMOTE_URL%
) else (
    echo [RYME AI] Adding GitHub remote: %REMOTE_URL%
    git remote add origin %REMOTE_URL%
)

REM ---------- 4. Authentication ----------
echo.
echo [RYME AI] How do you want to authenticate?
echo   1) GitHub CLI  (gh) - if installed and logged in
echo   2) Personal Access Token (PAT)
set /p "AUTH_MODE=Choice (1 or 2): "

if "%AUTH_MODE%"=="1" (
    where gh >nul 2>nul
    if errorlevel 1 (
        echo [ERROR] GitHub CLI (gh) is not installed.
        echo         Install it:  winget install GitHub.cli
        echo         Or choose option 2 and use a token.
        goto :fin
    )
    gh auth status >nul 2>nul
    if errorlevel 1 (
        echo [RYME AI] Not logged in with gh. Run:  gh auth login
        echo [ERROR] Please log in, then run this script again.
        goto :fin
    )
    echo [RYME AI] gh is authenticated.
    goto :ensure_repo
)

if "%AUTH_MODE%"=="2" (
    set /p "GH_TOKEN=Enter your Personal Access Token (PAT, repo scope): "
    if "%GH_TOKEN%"=="" (
        echo [ERROR] No token provided.
        goto :fin
    )
    echo [RYME AI] Using provided token...

    REM ---------- 4a. Auto-create the repo on GitHub if it does not exist ----------
    echo [RYME AI] Checking if repository exists on GitHub...
    powershell -NoProfile -Command "try { $r = Invoke-RestMethod -Uri 'https://api.github.com/repos/%GITHUB_USER%/%REPO_NAME%' -Headers @{Authorization='token %GH_TOKEN%'} -Method Get; if ($r.full_name) { Write-Host 'EXISTS' } } catch { Write-Host 'NOTFOUND' }" 2>nul | findstr /i "EXISTS" >nul
    if errorlevel 1 (
        echo [RYME AI] Repository not found - creating it on GitHub...
        powershell -NoProfile -Command "$body = @{name='%REPO_NAME%'; private=$false} | ConvertTo-Json; try { Invoke-RestMethod -Uri 'https://api.github.com/user/repos' -Method Post -Headers @{Authorization='token %GH_TOKEN%'; 'Content-Type'='application/json'} -Body $body | Out-Null; Write-Host 'CREATED' } catch { Write-Host 'FAILED' }" 2>nul | findstr /i "CREATED" >nul
        if errorlevel 1 (
            echo [ERROR] Could not create the repository automatically.
            echo         Create it manually: https://github.com/new
            echo         (name: %REPO_NAME%, public or private)
            echo         Then run this script again.
            goto :fin
        )
        echo [RYME AI] Repository created on GitHub.
    ) else (
        echo [RYME AI] Repository already exists.
    )
)

:ensure_repo
REM ---------- 5. Push ----------
echo.
echo [RYME AI] Pushing to %REMOTE_URL% (branch: %BRANCH%)...
echo.

if "%AUTH_MODE%"=="2" (
    set "AUTH_URL=https://%GITHUB_USER%:%GH_TOKEN%@github.com/%GITHUB_USER%/%REPO_NAME%.git"
    git push -u %AUTH_URL% %BRANCH%
) else (
    git push -u origin %BRANCH%
)

if errorlevel 1 (
    echo.
    echo [ERROR] Push failed.
    echo         - Check your username and token.
    echo         - Make sure your token has the "repo" scope.
    goto :fin
)

echo.
echo ===================================================
echo  SUCCESS! RYME AI is pushed to:
echo  https://github.com/%GITHUB_USER%/%REPO_NAME%
echo ===================================================

:fin
echo.
echo Done.
endlocal
