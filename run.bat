@echo off
rem Double-click to open CourtClip. The first run installs what it needs.
cd /d "%~dp0"
python --version >nul 2>&1 || (echo Python is missing: install it from python.org, tick "Add python.exe to PATH", then run this again. & pause & exit /b 1)
python -m pip install --quiet --upgrade -r requirements.txt || echo Couldn't check for updates (no internet?). Trying to open anyway.
python -m courtclip
pause
