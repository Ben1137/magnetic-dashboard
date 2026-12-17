@echo off
chcp 65001 >nul
title GeoMag - magnetic declination system
REM Amos: double-click to start. Close this window to stop the system.
cd /d %~dp0..
if not exist .venv\Scripts\python.exe (echo Run install_server.bat first & pause & exit /b 1)
if not exist frontend\dist\index.html (echo frontend\dist is missing - pull the repository again & pause & exit /b 1)

echo [1/3] Backup of the database before work...
call server\backup_db.bat

echo [2/3] Sync new measurement files from the raw folder into the database...
.venv\Scripts\python.exe backend\db\sync_raw_folder.py >> logs_sync.txt 2>&1
echo     (details in logs_sync.txt)
echo     Space weather: Kp index (GFZ) and 3-day storm forecast (NOAA)...
.venv\Scripts\python.exe backend\db\sync_space_weather.py >> logs_sync.txt 2>&1

echo [3/3] Starting the dashboard (the browser opens by itself)...
set PYTHONPATH=%CD%\backend
set GEOMAG_OPEN_BROWSER=1
.venv\Scripts\python.exe -m api >> logs_dashboard.txt 2>&1
