@echo off
rem VaarthAI terminal dictation loop (engine test without the UI). See README.
setlocal
set "VENV_PY=%~dp0.venv\Scripts\python.exe"
rem goto, not a block: a folder name such as "vaarthAI-main (1)" would end the block early
if exist "%VENV_PY%" goto run
echo VaarthAI is not installed yet. Run Setup.cmd in the main folder first.
exit /b 1
:run
"%VENV_PY%" -m vaarthai_sidecar.cli %*
