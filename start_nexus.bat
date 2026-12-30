@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -B -m uvicorn main:app --host 127.0.0.1 --port 8000
if errorlevel 1 pause
