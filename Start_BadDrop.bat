@echo off
title BadDrop DataKit Launcher
cd /d "%~dp0"

echo Starting BadDrop Python FastAPI Backend (port 8000)...
set "PY=python"
if exist "C:\Users\abdullah\AppData\Local\Python\pythoncore-3.14-64\python.exe" (
    set "PY=C:\Users\abdullah\AppData\Local\Python\pythoncore-3.14-64\python.exe"
)

start "BadDrop Backend (API)" cmd /k ""%PY%" -m uvicorn datakit.api:app --app-dir src --host 127.0.0.1 --port 8000"

echo Starting BadDrop Dashboard Frontend (port 5173)...
start "BadDrop Frontend (UI)" cmd /k "cd /d "%~dp0meridian" && npm run dev -- --host 127.0.0.1 --port 5173"

echo Waiting for servers to boot...
timeout /t 4 /nobreak >nul
start "" "http://127.0.0.1:5173"

echo BadDrop Dashboard opened at http://127.0.0.1:5173
