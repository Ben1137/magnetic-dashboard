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

echo [3/3] Starting dashboard at http://localhost:8501 ...
start "" /b cmd /c "timeout /t 4 >nul & start http://localhost:8501"
set PYTHONPATH=%CD%\backend
.venv\Scripts\python.exe -m api >> logs_dashboard.txt 2>&1
