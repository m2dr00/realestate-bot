@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python launcher "py" was not found. Install Python 3.11+ first.
    pause
    exit /b 1
)

if not exist ".venv" (
    echo [1/4] Creating virtual environment...
    py -3 -m venv .venv
)

echo [2/4] Installing dependencies...
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
pip install -r requirements.txt

if not exist ".env" (
    echo [3/4] Creating .env from .env.example...
    copy ".env.example" ".env" >nul
    echo.
    echo [!] Open .env and set BOT_TOKEN and OWNER_IDS, then run this file again.
    pause
    exit /b 0
)

echo [4/4] Starting the bot...
python bot.py
pause
