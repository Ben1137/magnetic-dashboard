@echo off
chcp 65001 >nul
REM =====================================================================
REM  Geomagnetic declination system - one-time install on Windows Server
REM  Run as Administrator from the dashboard folder (e.g. C:\GeoMag\magnetic_dashboard)
REM  Requires: Python 3.11/3.12 (64-bit) and PostgreSQL 19 (or 14+) + PostGIS already installed
REM =====================================================================
cd /d %~dp0..
call server\pg_bin.bat || (pause & exit /b 1)
echo     PostgreSQL: %PGBIN%
set PSQL="%PGBIN%\psql.exe"

echo [1/5] Python virtual environment...
where py >nul 2>nul || (echo Python not found - install Python 3.12 64-bit first & pause & exit /b 1)
if not exist .venv py -3 -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip >nul
if exist wheels (
  echo     installing from local wheels folder ^(offline^)
  .venv\Scripts\pip install --no-index --find-links wheels -r backend\requirements.txt || goto :err
) else (
  .venv\Scripts\pip install -r backend\requirements.txt || goto :err
)

echo [2/5] config.ini...
if not exist config.ini (
  copy server\config.example.ini config.ini >nul
  echo     Edit config.ini now: set the geomag_app password ^(and meas_path^). Then press a key.
  notepad config.ini
  pause
)

echo [3/5] Tables (schema geomag)...
echo     enter the password of geomag_admin when asked
%PSQL% -h localhost -U geomag_admin -d geomag -v ON_ERROR_STOP=1 -f backend\db\schema.sql || goto :err
%PSQL% -h localhost -U geomag_admin -d geomag -c "GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA geomag TO geomag_app; GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA geomag TO geomag_app; GRANT SELECT ON ALL TABLES IN SCHEMA geomag TO geomag_read;"

echo [4/5] First import of MEAS.xlsx (skip with Ctrl+C)...
set /p MEAS="Full path of Meas.xlsx (Enter = skip): "
if not "%MEAS%"=="" .venv\Scripts\python backend\db\load_to_postgres.py "%MEAS%"

echo [5/5] Nightly database backup (02:00)...
schtasks /Create /F /TN "GeoMag DB backup" /SC DAILY /ST 02:00 /RU SYSTEM /TR "\"%~dp0backup_db.bat\"" >nul
REM No firewall rule and no auto-start: the dashboard listens on 127.0.0.1 only and is started by run_dashboard.bat.

echo.
echo Done. Amos starts the system with run_dashboard.bat (desktop shortcut recommended).
pause
exit /b 0
:err
echo *** install failed - see message above ***
pause
exit /b 1
