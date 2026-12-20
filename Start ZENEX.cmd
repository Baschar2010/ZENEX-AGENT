@echo off
setlocal
rem ZENEX AGENT — einheitlicher Start (OpenJarvis + OpenUltron)
rem Startet Backend, Desktop-Tray/Orb und HUD mit RAM-Optimierung (Ziel <= 8 GB).
cd /d "%~dp0"

if not defined ZENEX_RAM_BUDGET_MB set "ZENEX_RAM_BUDGET_MB=8192"
if not defined ZENEX_MAX_CONCURRENT_INFERENCE set "ZENEX_MAX_CONCURRENT_INFERENCE=1"
if not defined ULTRON_NUM_CTX set "ULTRON_NUM_CTX=4096"
if not defined ULTRON_NUM_GPU set "ULTRON_NUM_GPU=0"
if not defined OLLAMA_MAX_LOADED_MODELS set "OLLAMA_MAX_LOADED_MODELS=1"
if not defined OLLAMA_NUM_PARALLEL set "OLLAMA_NUM_PARALLEL=1"
if not defined OMP_NUM_THREADS set "OMP_NUM_THREADS=4"
if not defined OPENBLAS_NUM_THREADS set "OPENBLAS_NUM_THREADS=4"
if not defined ZENEX_LANG set "ZENEX_LANG=de-DE"
if not defined ZENEX_GERMAN_VOICE set "ZENEX_GERMAN_VOICE=de-DE-ConradNeural"

set "PYTHONPATH=%~dp0src;%PYTHONPATH%"
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" -m ultron.ultron_desktop --open
) else if exist ".venv\Scripts\python.exe" (
    start "" ".venv\Scripts\python.exe" -m ultron.ultron_desktop --open
) else (
    echo [ZENEX AGENT] Keine virtuelle Umgebung (.venv) gefunden.
    echo Bitte fuehre zuerst aus: powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1
    pause
    exit /b 1
)
