@echo off
title SanPrint - Local Print-Shop Server
cd /d "%~dp0"

echo ==============================================================
echo   SanPrint - Print-Shop Order Digitalisation System
echo ==============================================================
echo.

where python >nul 2>nul
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Python is not installed or not in your system PATH.
    echo Please install Python 3.10+ from https://www.python.org/downloads/
    pause
    exit /b 1
)

echo [1/2] Checking and installing required Python packages...
python -m pip install -r requirements.txt --quiet
if %ERRORLEVEL% NEQ 0 (
    echo [WARNING] Could not install packages with --quiet. Retrying with full output...
    python -m pip install -r requirements.txt
)

echo.
echo [2/2] Starting SanPrint Server...
echo   - Customer Page       : http://localhost:5000/
echo   - Shopkeeper Dashboard: http://localhost:5000/admin
echo.
start "" "http://localhost:5000/admin"
python app.py
pause
