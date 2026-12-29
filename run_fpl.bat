@echo off
cd /d "%~dp0"
echo Running FPL process...
python fetch_fpl.py && python merge.py && (python my_team.py || echo My Team step failed, continuing) && python generate_dashboard.py
if %errorlevel% neq 0 (
    echo.
    echo Process failed. See error above.
    pause
)
