@echo off
cd /d "%~dp0runtime"
if not exist "..\.venv\Scripts\python.exe" (
 echo Run START.cmd once to install dependencies.
 pause
 exit /b 1
)
"..\.venv\Scripts\python.exe" -m scripts.refresh_catalog --mode prices --live --limit 20 --report ../DB_REFRESH_PRICE_PREVIEW.json
pause
