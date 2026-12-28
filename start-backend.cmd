@echo off
setlocal
cd /d "%~dp0backend"

if not exist ".venv\Scripts\python.exe" (
  echo [YES] backend\.venv is missing. Follow README section 3 to install dependencies first.
  exit /b 1
)

if not exist ".env" (
  echo [YES] backend\.env is missing. Copy .env.example to .env and set SECRET_KEY first.
  exit /b 1
)

echo [YES] Starting backend at http://127.0.0.1:8000
echo [YES] Web console: http://127.0.0.1:8000/admin/
echo [YES] API docs:    http://127.0.0.1:8000/docs
echo [YES] Keep this window open. Press Ctrl+C to stop the server.

".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
