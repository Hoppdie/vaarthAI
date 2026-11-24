@echo off
rem VaarthAI terminal dictation loop (engine test without the UI). See README.
setlocal
set "HERE=%~dp0"
set "VENV_PY=%HERE%.venv\Scripts\python.exe"
if not exist "%VENV_PY%" (
    echo ERROR: venv missing. In %HERE% run:  python -m venv .venv  then  .venv\Scripts\pip install -e .
    exit /b 1
)
"%VENV_PY%" -m vaarthai_sidecar.cli %*
