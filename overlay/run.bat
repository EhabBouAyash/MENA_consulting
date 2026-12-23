@echo off
rem Windows launcher for the client desk. Double-click it, or run it from this folder.
cd /d "%~dp0"

if not exist .venv (
  py -3 -m venv .venv 2>nul || python -m venv .venv
  if errorlevel 1 (
    echo Python 3 is needed. Install it from python.org, tick "Add python.exe to PATH", then run this again.
    pause
    exit /b 1
  )
  .venv\Scripts\python -m pip install -r requirements.txt
)

rem Pick up libraries added after the first install, such as Windows text reading.
.venv\Scripts\python -m pip install -q -r requirements.txt

if not exist .env (
  copy .env.example .env >nul
  echo Created .env. Add your API key on the OPENAI_API_KEY line, save, and run run.bat again.
  pause
  exit /b 1
)

.venv\Scripts\python app.py
if errorlevel 1 pause
