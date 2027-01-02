@echo off
rem Double-click to open CourtClips. The first run installs what it needs, in .venv, so no other program on this computer is changed.
cd /d "%~dp0"
python --version >nul 2>&1 || (echo Python is missing: install it from python.org, tick "Add python.exe to PATH", then run this again. & pause & exit /b 1)
rem Also repairs a first run that was cut short
.venv\Scripts\python.exe -m pip --version >nul 2>&1 || python -m venv .venv || (echo Could not set up CourtClips. Delete the .venv folder beside run.bat, then run this again. & pause & exit /b 1)
.venv\Scripts\python.exe -m pip install --quiet --disable-pip-version-check --upgrade -r requirements.txt || echo Couldn't check for updates (no internet?). Trying to open anyway.
.venv\Scripts\python.exe -m courtclips
pause
