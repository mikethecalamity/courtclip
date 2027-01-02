@echo off
rem Double-click to name the ref's signals. A second window: CourtClip can be running matches in the first.
cd /d "%~dp0"
.venv\Scripts\python.exe -m pip --version >nul 2>&1 || (echo Run run.bat once first: it sets CourtClip up. & pause & exit /b 1)
.venv\Scripts\python.exe -m courtclip signals
pause
