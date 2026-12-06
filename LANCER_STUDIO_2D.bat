@echo off
title RYME Studio 2D (serveur) - fermez cette fenetre pour arreter
cd /d "%~dp0"
set "RYME_PAGE=http://127.0.0.1:8000/chat-page#studio"
call "%~dp0LANCER_RYME_AI.bat"
