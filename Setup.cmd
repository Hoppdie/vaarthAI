@echo off
rem VaarthAI setup. Double-click to install; run it again any time to repair or resume.
rem
rem This file only finds a suitable Python, then hands over to scripts\setup.py,
rem which you can open and read. Nothing here is compiled, nothing needs
rem administrator rights, and no Windows security setting is changed.
setlocal
title VaarthAI setup

if not exist "%~dp0scripts\setup.py" (
    echo.
    echo scripts\setup.py is missing. If you opened Setup.cmd from inside the ZIP,
    echo right-click the ZIP, choose Extract All, and run Setup.cmd from that folder.
    echo.
    pause
    exit /b 1
)

rem Python 3.12 to 3.14, 64-bit. Not the old Microsoft Store Python: Windows
rem redirects its AppData, so settings.json and glossary.json would be hidden.
set "TEST=import sys,struct; ok=(3,12)<=sys.version_info[:2]<=(3,14) and struct.calcsize('P')==8 and 'WindowsApps' not in sys.base_prefix; sys.exit(0 if ok else 1)"
set "PY="

for %%V in (14 13 12) do for %%P in (
    "%LOCALAPPDATA%\Programs\Python\Python3%%V\python.exe"
    "%LOCALAPPDATA%\Python\pythoncore-3.%%V-64\python.exe"
    "%ProgramFiles%\Python3%%V\python.exe"
    "%SystemDrive%\Python3%%V\python.exe"
) do if not defined PY if exist "%%~P" "%%~P" -I -c "%TEST%" >nul 2>nul && set "PY=%%~P"

if not defined PY for /f "delims=" %%P in ('where python 2^>nul') do if not defined PY "%%~P" -I -c "%TEST%" >nul 2>nul && set "PY=%%~P"

if not defined PY (
    echo.
    echo VaarthAI needs Python 3.12, 3.13 or 3.14, 64-bit. None was found on this PC.
    echo Python 3.15 is too new: the speech engine we use has no version for it yet.
    echo.
    where winget >nul 2>nul
    if errorlevel 1 (
        echo Please install Python 3.14 from https://www.python.org/downloads/windows/
        echo Choose "Windows installer, 64-bit" under a Python 3.14 release, not 3.15.
        echo Then run Setup.cmd again.
        echo.
        pause
        exit /b 1
    )
    choice /c YN /n /m "Install Python 3.14 from python.org now, using Windows' own winget? [Y/N] "
    if errorlevel 2 (
        echo Nothing was installed. Run Setup.cmd again when you are ready.
        pause
        exit /b 1
    )
    winget install --id Python.Python.3.14 --exact --source winget --scope user
    if errorlevel 1 (
        echo.
        echo Python was not installed. You can get it from https://www.python.org/downloads/windows/
        echo Choose a Python 3.14 release, then run Setup.cmd again.
        pause
        exit /b 1
    )
    call "%~f0" %*
    exit /b
)

"%PY%" -I -X utf8 "%~dp0scripts\setup.py" %*
set "RESULT=%ERRORLEVEL%"
echo.
pause
exit /b %RESULT%
