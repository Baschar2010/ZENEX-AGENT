@echo off
setlocal
rem ZENEX AGENT — Automatischer Windows-Installer (erkennt Hardware, Python, GGUF-Modelle)
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\zenex-setup.ps1" -Mode install -WithVoice -WithDesktop
pause
