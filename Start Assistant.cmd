@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo Missing environment. Follow setup in README.md.
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" -m assistant
