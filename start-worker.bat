@echo off
setlocal
cd /d "%~dp0backend"

if not defined CELERY_BROKER_URL (
    echo CELERY_BROKER_URL is not configured. The worker will not start without a broker.
    exit /b 1
)
if not exist ".\venv\Scripts\celery.exe" (
    echo Backend Celery executable was not found at backend\venv\Scripts\celery.exe
    exit /b 1
)

if not defined CELERY_WORKER_LOGLEVEL set "CELERY_WORKER_LOGLEVEL=INFO"
if not defined CELERY_WORKER_POOL set "CELERY_WORKER_POOL=solo"
if not defined CELERY_WORKER_CONCURRENCY set "CELERY_WORKER_CONCURRENCY=1"

echo Starting Celery worker with broker configured.
.\venv\Scripts\celery -A celery_app.celery_app worker --loglevel=%CELERY_WORKER_LOGLEVEL% --pool=%CELERY_WORKER_POOL% --concurrency=%CELERY_WORKER_CONCURRENCY%
exit /b %ERRORLEVEL%
