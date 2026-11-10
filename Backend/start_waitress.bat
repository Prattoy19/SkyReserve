@echo off
cd /d "%~dp0"
"%~dp0.venv\Scripts\python.exe" -m waitress --listen=127.0.0.1:5000 wsgi:app
pause
