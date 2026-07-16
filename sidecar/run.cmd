@echo off
rem VaarthAI launcher. Venv is built on the system Python (C:\Python314).
setlocal
set "HERE=%~dp0"
set "VENV_PY=%HERE%.venv\Scripts\python.exe"
if not exist "%VENV_PY%" (
    echo ERROR: venv missing. Run: C:\Python314\python.exe -m venv .venv ^&^& .venv\Scripts\pip install -e .
    exit /b 1
)
"%VENV_PY%" -m vaarthai_sidecar.cli %*
