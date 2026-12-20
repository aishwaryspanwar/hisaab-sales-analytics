@echo off
REM ---------------------------------------------------------------
REM  Hisaab - Sales Analytics and Demand Forecasting System
REM  Double-click this file to start the project.
REM  MongoDB must be installed and running on localhost:27017.
REM ---------------------------------------------------------------
cd /d "%~dp0"

if not exist venv (
    echo Creating virtual environment...
    python -m venv venv
    call venv\Scripts\activate
    pip install -r requirements.txt
) else (
    call venv\Scripts\activate
)

set /p LOAD="Load sample data? This deletes existing data. (y/N): "
if /i "%LOAD%"=="y" python seed_data.py

echo.
echo Open http://127.0.0.1:8000 in your browser.  Press Ctrl+C to stop.
uvicorn app.main:app --reload
