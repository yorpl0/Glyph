@echo off
setlocal
cd /d "%~dp0"
".bench\eval\Scripts\python.exe" benchmarks\preview.py
if errorlevel 1 pause
