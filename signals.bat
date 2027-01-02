@echo off
rem Double-click to name the ref's signals. A second window: CourtClips can be running matches in the first.
cd /d "%~dp0"
.venv\Scripts\python.exe -m pip --version >nul 2>&1 || (echo Run run.bat once first: it sets CourtClips up. & pause & exit /b 1)
.venv\Scripts\python.exe -m courtclips signals
pause
