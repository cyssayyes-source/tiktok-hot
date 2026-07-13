@echo off
echo ============================================
echo   TikTok Pulse - Initialize Database
echo ============================================
echo.

echo Creating tables...
cd /d "%~dp0crawler"
.\venv\Scripts\python main.py initdb
if errorlevel 1 (
  echo Database initialization failed.
  exit /b 1
)

echo.
echo Done! All tables created in PostgreSQL (tiktok_hot).
pause
