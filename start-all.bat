@echo off
echo ============================================
echo   TikTok Pulse - Starting All Services
echo ============================================
echo.

echo [1/2] Starting Backend (FastAPI) on port 8000...
start "TikTok-Backend" cmd /c "cd /d "%~dp0backend" && .\venv\Scripts\python -m uvicorn main:app --host 127.0.0.1 --port 8000"

timeout /t 3 /nobreak >nul

echo [2/2] Starting Frontend (Vite + React) on port 5173...
start "TikTok-Frontend" cmd /c "cd /d "%~dp0frontend" && npm run dev"

echo.
echo Backend:  http://127.0.0.1:8000
echo Frontend: http://localhost:5173
echo API Docs: http://localhost:8000/docs
echo.
echo Press any key to close this window (servers keep running).
pause
