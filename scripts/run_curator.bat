@echo off
REM Medium Curator - Windows Batch Script
REM Run this via Task Scheduler for daily automation

cd /d "%~dp0\.."
call venv\Scripts\activate.bat 2>nul || echo Virtual env not found, using system Python

python src\main.py %*

exit /b %ERRORLEVEL%
