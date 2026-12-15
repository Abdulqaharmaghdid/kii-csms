@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
title KII Central Store server
cd /d "%~dp0"

set PYLAUNCH=
py -3.13 -c "import sys" >nul 2>nul
if not errorlevel 1 set PYLAUNCH=py -3.13
if not defined PYLAUNCH (
  py -3.12 -c "import sys" >nul 2>nul
  if not errorlevel 1 set PYLAUNCH=py -3.12
)
if not defined PYLAUNCH (
  py -3.11 -c "import sys" >nul 2>nul
  if not errorlevel 1 set PYLAUNCH=py -3.11
)
if not defined PYLAUNCH (
  echo Python 3.11 or newer is required. Please install Python 3.12 or 3.13.
  goto failed
)

if exist .venv\Scripts\python.exe (
  .venv\Scripts\python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
  if errorlevel 1 (
    echo The existing .venv uses Python older than 3.11.
    echo Please close the server, delete or rename the .venv folder, then run this file again.
    goto failed
  )
) else (
  echo Installing Python environment (first run only, needs internet)...
  %PYLAUNCH% -m venv .venv
  if errorlevel 1 goto failed
)

.venv\Scripts\python -c "import fastapi, uvicorn, sqlalchemy" >nul 2>nul
if errorlevel 1 (
  echo Installing or repairing dependencies...
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\python -m pip install -r requirements.txt
  if errorlevel 1 goto failed
)

start /min "" cmd /c "timeout /t 3 >nul & start http://localhost:8000"
.venv\Scripts\python run_server.py %*
pause
exit /b 0

:failed
echo.
echo Setup failed. Check that Python 3.11+ is installed and that pip can download packages.
pause
exit /b 1
