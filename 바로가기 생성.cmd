@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\Vitality.ps1" -Install
if errorlevel 1 pause
