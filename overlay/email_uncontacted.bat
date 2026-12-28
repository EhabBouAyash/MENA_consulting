@echo off
rem Emails companies in companies.csv that have not been contacted yet.
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Run run.bat once first, so the Python environment exists.
  exit /b 1
)

if not exist "companies.csv" (
  echo companies.csv is missing from this folder.
  exit /b 1
)

".venv\Scripts\python.exe" email_uncontacted.py %*
