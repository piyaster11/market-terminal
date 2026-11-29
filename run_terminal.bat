@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\activate.bat" (
  echo No virtual environment at .venv. See app\README.md
  exit /b 1
)
call .venv\Scripts\activate.bat
cd app
textual serve "python app.py"
