@echo off
chcp 65001 >nul
REM =====================================================================
REM  Geomagnetic declination system - one-time install on Windows Server
REM  Run as Administrator from the dashboard folder (e.g. C:\GeoMag\magnetic_dashboard)
REM  Requires: Python 3.13 (64-bit; 3.12 / 3.14 also work) and PostgreSQL 19 (or 14+) + PostGIS already installed.
REM  NOT Python 3.15: some packages (pykrige) have no ready-made Windows build for it yet, so pip tries to
REM  compile them - that needs a C++ compiler and is blocked by the server's software restrictions
REM  ("This operation has been cancelled due to restrictions in effect on this computer").
REM =====================================================================
cd /d %~dp0..
call server\pg_bin.bat || (pause & exit /b 1)
echo     PostgreSQL: %PGBIN%
set PSQL="%PGBIN%\psql.exe"

echo [1/5] Python virtual environment...
where py >nul 2>nul || (echo Python launcher ^(py^) not found - install Python 3.13 64-bit from python.org first & pause & exit /b 1)
set "PYV="
for %%v in (3.13 3.12 3.14) do (
  if not defined PYV py -%%v -c "import struct,sys; sys.exit(struct.calcsize('P')!=8)" >nul 2>nul && set "PYV=%%v"
)
if not defined PYV (
  echo *** No 64-bit Python 3.13 / 3.12 / 3.14 found. Installed:
  py -0p
  echo     Python 3.15 is too new for some packages. Install Python 3.13 64-bit:
  echo     https://www.python.org/downloads/windows/  ^(Windows installer 64-bit; "Add to PATH" not needed^)
  echo     It can live next to 3.15. Then run install_server.bat again.
  pause & exit /b 1
)
echo     using Python %PYV%
REM A .venv made earlier with another Python (e.g. 3.15) is removed and made again.
if exist .venv\Scripts\python.exe (
  .venv\Scripts\python.exe -c "import sys; sys.exit(sys.version_info[:2] != tuple(map(int, '%PYV%'.split('.'))))" >nul 2>nul || (
    echo     removing old .venv ^(different Python version^)
    rmdir /s /q .venv
  )
)
if not exist .venv\Scripts\python.exe py -%PYV% -m venv .venv || goto :err
.venv\Scripts\python.exe -m pip install --upgrade pip >nul
REM --only-binary: never compile anything on the server (only ready-made wheels).
if exist wheels (
  echo     installing from local wheels folder ^(offline^)
  .venv\Scripts\python.exe -m pip install --only-binary=:all: --no-index --find-links wheels -r backend\requirements.txt || goto :err
) else (
  .venv\Scripts\python.exe -m pip install --only-binary=:all: -r backend\requirements.txt || goto :err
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
REM No firewall rule here: the dashboard listens on 127.0.0.1 until open_to_org_network.bat is run. No auto-start.

echo.
echo Done. Amos starts the system with run_dashboard.bat (desktop shortcut recommended).
pause
exit /b 0
:err
echo *** install failed - see message above ***
pause
exit /b 1
