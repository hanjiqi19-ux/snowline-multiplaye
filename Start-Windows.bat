@echo off
setlocal
cd /d "%~dp0server"
if exist ".venv\Scripts\python.exe" goto ready
where py >nul 2>nul
if errorlevel 1 goto checkpython
py -3 -m venv .venv
if exist ".venv\Scripts\python.exe" goto ready
:checkpython
python -m venv .venv
if not exist ".venv\Scripts\python.exe" goto error
:ready
".venv\Scripts\python.exe" -c "import aiohttp" >nul 2>nul
if errorlevel 1 (
 ".venv\Scripts\python.exe" -m pip install -r requirements.txt
 if errorlevel 1 goto error
)
".venv\Scripts\python.exe" launch.py
if errorlevel 1 goto error
exit /b 0
:error
echo Cannot start Snowline. Use Python 3.11 or newer and check your internet connection on first launch.
pause
exit /b 1
