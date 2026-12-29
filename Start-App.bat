@echo off
setlocal
title YT Shorts Autopilot
cd /d "%~dp0"

echo.
echo ============================================
echo   YT Shorts Autopilot - App Launcher
echo ============================================
echo.

if not defined PORT set PORT=8000

REM Build frontend only if dist is missing
if not exist "frontend\dist\index.html" (
  where node >nul 2>nul
  if errorlevel 1 (
    echo [ERROR] Frontend build missing aur Node.js installed nahi hai.
    echo Kripya GitHub Releases se pre-built ZIP download karein ya Node.js install karein.
    pause
    exit /b 1
  )
  echo Frontend build ho raha hai (sirf pehli baar)...
  pushd frontend
  call npm install && call npm run build
  popd
)

REM Prefer Python virtual environment locally
where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python 3.11+ nahi mila! https://www.python.org/downloads/ se install karein.
  echo Install karte waqt "Add Python to PATH" tick zaroor karein.
  pause
  exit /b 1
)

if not exist "backend\.venv\Scripts\python.exe" (
  echo Python environment setup ho raha hai (sirf pehli baar)...
  python -m venv backend\.venv
  call backend\.venv\Scripts\pip install --upgrade pip -q
  call backend\.venv\Scripts\pip install -r backend\requirements.txt
)

set PYTHONPATH=%~dp0backend;%~dp0

echo.
echo App ready! Browser khul raha hai: http://localhost:%PORT%
echo Band karne ke liye is window ko close karein.
echo.

start "" cmd /c "timeout /t 3 /nobreak >nul && start http://localhost:%PORT%"
backend\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port %PORT% --app-dir backend
pause
