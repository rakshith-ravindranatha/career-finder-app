@echo off
title Career Finder
cd /d "%~dp0"
echo.
echo  ╔══════════════════════════════════════════╗
echo  ║        Career Finder  •  Starting...           ║
echo  ╚══════════════════════════════════════════╝
echo.
echo  Opening dashboard at http://localhost:5757
echo  Press Ctrl+C in this window to stop the server.
echo.
python server.py
pause
