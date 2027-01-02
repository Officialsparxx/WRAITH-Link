@echo off
setlocal
cd /d "%~dp0" || exit /b 2
title WRAITH - Riviera - Receive only
"%~dp0WRAITH-Key-On.exe" --capture
set "result=%ERRORLEVEL%"
echo.
pause
exit /b %result%
