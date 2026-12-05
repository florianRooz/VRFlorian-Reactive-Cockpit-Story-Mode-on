@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0RUN_WITH_PYTHON.ps1" -Mode assemble-test
set "rc_exit=%errorlevel%"
pause
exit /b %rc_exit%
