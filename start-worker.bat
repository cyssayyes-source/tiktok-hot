@echo off
cd /d "%~dp0backend"
.\venv\Scripts\celery -A celery_app.celery_app worker --loglevel=INFO --pool=solo
pause
