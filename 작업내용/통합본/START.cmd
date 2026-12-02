@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" py -3 -m venv .venv
if not exist ".venv\Scripts\python.exe" goto fail
if exist ".venv\ready-v1" goto run
".venv\Scripts\python.exe" -m pip install -r requirements-local.txt
if errorlevel 1 goto fail
echo ready>".venv\ready-v1"
:run
".venv\Scripts\python.exe" launch.py %*
if not errorlevel 1 exit /b 0
:fail
pause
exit /b 1
