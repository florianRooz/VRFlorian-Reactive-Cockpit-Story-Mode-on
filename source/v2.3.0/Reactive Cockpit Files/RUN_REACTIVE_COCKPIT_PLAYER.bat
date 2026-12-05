@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0RUN_WITH_PYTHON.ps1" -Mode player
if errorlevel 1 pause
