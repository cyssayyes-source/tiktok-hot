@echo off
echo ============================================
echo   TikTok Pulse - Starting All Services
echo ============================================
echo.

if /I "%APP_ENV%"=="production" if not defined UVICORN_HOST (
    echo Production requires an explicit UVICORN_HOST value.
    exit /b 1
)
if not defined UVICORN_HOST set "UVICORN_HOST=127.0.0.1"
if not defined UVICORN_PORT set "UVICORN_PORT=8000"
if not defined FRONTEND_PORT set "FRONTEND_PORT=5173"

echo [1/2] Starting Backend (FastAPI) on %UVICORN_HOST%:%UVICORN_PORT%...
start "TikTok-Backend" cmd /c "cd /d "%~dp0backend" && .\venv\Scripts\python -m uvicorn main:app --host %UVICORN_HOST% --port %UVICORN_PORT%"

timeout /t 3 /nobreak >nul

echo [2/2] Starting Frontend (Vite + React) on port %FRONTEND_PORT%...
start "TikTok-Frontend" cmd /c "cd /d "%~dp0frontend" && npm run dev -- --port %FRONTEND_PORT%"

echo.
echo Backend:  http://%UVICORN_HOST%:%UVICORN_PORT%
echo Frontend: http://localhost:%FRONTEND_PORT%
echo API Docs: http://%UVICORN_HOST%:%UVICORN_PORT%/docs
echo.
echo Press any key to close this window (servers keep running).
pause
