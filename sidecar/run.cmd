@echo off
rem VaarthAI launcher - bypasses venv trampolines (they fail in some shells).
rem Calls the uv-managed base Python directly and points it at the venv's packages.
setlocal
set "BASE_PY=%APPDATA%\uv\python\cpython-3.12.13-windows-x86_64-none\python.exe"
set "HERE=%~dp0"
set "PYTHONPATH=%HERE%.venv\Lib\site-packages;%HERE%"
if not exist "%BASE_PY%" (
    echo ERROR: Python not found at %BASE_PY%
    exit /b 1
)
"%BASE_PY%" -m vaarthai_sidecar.cli %*
