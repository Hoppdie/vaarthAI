@echo off
rem VaarthAI - free local dictation (EN/Tamil/Tanglish -> English text).
rem Launches the app with no console window.
setlocal
set "PYW=%~dp0sidecar\.venv\Scripts\pythonw.exe"
if not exist "%PYW%" (
    echo VaarthAI is not installed yet. Run Setup.cmd first.
    pause
    exit /b 1
)
rem /D: Python then finds the app even after this folder was moved or renamed
start "" /D "%~dp0sidecar" "%PYW%" -m vaarthai_app
