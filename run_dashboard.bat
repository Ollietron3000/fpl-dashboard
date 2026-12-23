@echo off
cd /d "%~dp0"
echo Regenerating dashboard...
python generate_dashboard.py
if %errorlevel% neq 0 (
    echo.
    echo Failed. See error above.
    pause
)
