@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Pripravuji virtualni prostredi...
  py -m venv .venv
  if errorlevel 1 (
    echo Python nebyl nalezen. Nainstaluj Python 3.10+.
    pause
    exit /b 1
  )
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo Instalace zavislosti selhala.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" main.py
pause
