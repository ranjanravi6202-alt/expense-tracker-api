@echo off
cd /d "%~dp0"
if not exist .venv (
    echo Creating Python virtual environment...
    python -m venv .venv
)
call .venv\Scripts\activate.bat
echo Installing dependencies...
pip install -r requirements.txt
echo.
echo ====================================================
echo  Web App:  http://127.0.0.1:8000
echo  API Docs: http://127.0.0.1:8000/docs
echo ====================================================
echo.
uvicorn app.main:app --reload
pause
