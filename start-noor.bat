@echo off
rem Double-click to start Noor. Pass -Setup, -Update or -AddToStartup to change what it does.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-noor.ps1" %*
if errorlevel 1 pause
