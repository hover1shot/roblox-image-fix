@echo off
setlocal
cd /d "%~dp0"
set "MODE="
if /i "%~1"=="undo" set "MODE=--undo"
if /i "%~1"=="check" set "MODE=--check"
if not "%~1"=="" if not defined MODE (
    echo Usage: roblox.bat [check^|undo]
    exit /b 2
)
set "PY=py -3"
py -3 -I -c "import sys; sys.exit(sys.version_info < (3,9))" >nul 2>&1
if errorlevel 1 (
    set "PY=python"
    python -I -c "import sys; sys.exit(sys.version_info < (3,9))" >nul 2>&1
    if errorlevel 1 (
        echo Install Python 3.9 or later from python.org and enable the Python launcher.
        pause
        exit /b 1
    )
)
if "%MODE%"=="--check" goto run
%PY% -I -c "import ctypes,sys; sys.exit(not ctypes.windll.shell32.IsUserAnAdmin())"
if errorlevel 1 goto elevate
:run
%PY% -I "%~dp0roblox_images.py" %MODE%
set "RESULT=%ERRORLEVEL%"
if not "%MODE%"=="--check" pause
exit /b %RESULT%
:elevate
set "RB_SCRIPT=%~f0"
powershell.exe -NoProfile -Command "try { $p = @{FilePath=$env:RB_SCRIPT; Verb='RunAs'; Wait=$true; PassThru=$true; ErrorAction='Stop'}; if ($env:MODE -eq '--undo') { $p.ArgumentList='undo' }; exit (Start-Process @p).ExitCode } catch { Write-Host $_.Exception.Message; exit 1 }"
exit /b %ERRORLEVEL%
