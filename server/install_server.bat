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
REM Finds a 64-bit Python 3.13 / 3.12 / 3.14 (the py launcher is NOT required), in this order:
REM   1. first argument:      install_server.bat "D:\Python313\python.exe"
REM   2. PYTHON_EXE variable: set PYTHON_EXE=D:\Python313\python.exe
REM   3. py launcher, if installed
REM   4. usual install folders (python.org installer for one user / all users, Python install manager, C:\PythonXY)
REM   5. python.exe on PATH (the Microsoft Store stub in WindowsApps is ignored)
set "PYEXE="
if not "%~1"=="" call :trypy "%~1"
if not defined PYEXE if defined PYTHON_EXE call :trypy "%PYTHON_EXE%"
if not defined PYEXE (
  where py >nul 2>nul && for %%v in (3.13 3.12 3.14) do if not defined PYEXE for /f "delims=" %%p in ('py -%%v -c "import sys;print(sys.executable)" 2^>nul') do call :trypy "%%p"
)
for %%v in (313 312 314) do (
  if not defined PYEXE call :trypy "%LocalAppData%\Programs\Python\Python%%v\python.exe"
  if not defined PYEXE call :trypy "%ProgramFiles%\Python%%v\python.exe"
  if not defined PYEXE call :trypy "C:\Python%%v\python.exe"
)
for %%v in (3.13 3.12 3.14) do (
  if not defined PYEXE call :trypy "%LocalAppData%\Python\pythoncore-%%v-64\python.exe"
)
if not defined PYEXE for /f "delims=" %%p in ('where python 2^>nul') do if not defined PYEXE call :trypy "%%p"
if not defined PYEXE (
  echo *** No 64-bit Python 3.13 / 3.12 / 3.14 found.
  echo     Python 3.15 is too new for some packages. Install Python 3.13 64-bit:
  echo     https://www.python.org/downloads/windows/  ^(Windows installer 64-bit^)
  echo     It can live next to 3.15. If it is installed in another folder, give its python.exe:
  echo         install_server.bat "D:\path\to\python.exe"
  pause & exit /b 1
)
for /f "delims=" %%v in ('call "%PYEXE%" -c "import sys;print(*sys.version_info[:2],sep=chr(46))"') do set "PYV=%%v"
echo     using Python %PYV%: %PYEXE%
REM A .venv made earlier with another Python (e.g. 3.15) is removed and made again.
if exist .venv\Scripts\python.exe (
  .venv\Scripts\python.exe -c "import sys; sys.exit(sys.version_info[:2] != tuple(map(int, '%PYV%'.split('.'))))" >nul 2>nul || (
    echo     removing old .venv ^(different Python version^)
    rmdir /s /q .venv
  )
)
if not exist .venv\Scripts\python.exe "%PYEXE%" -m venv .venv || goto :err
REM The org firewall inspects HTTPS. pip trusts the Windows certificate store; if the firewall's root
REM certificate is not there (CERTIFICATE_VERIFY_FAILED), export it from the browser (padlock - certificate -
REM root - export, Base-64) to server\certs\org-ca.pem. It is then used for this .venv (.venv\pip.ini).
if exist server\certs\org-ca.pem (
  echo     using org root certificate server\certs\org-ca.pem for pip
  > .venv\pip.ini echo [global]
  >> .venv\pip.ini echo cert = %CD%\server\certs\org-ca.pem
)
.venv\Scripts\python.exe -m pip install --upgrade pip >nul
REM --only-binary: never compile anything on the server (only ready-made wheels).
if exist wheels (
  echo     installing from local wheels folder ^(offline^)
  .venv\Scripts\python.exe -m pip install --only-binary=:all: --no-index --find-links wheels -r backend\requirements.txt || goto :err
) else (
  .venv\Scripts\python.exe -m pip install --only-binary=:all: -r backend\requirements.txt || goto :sslhelp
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
:sslhelp
echo.
echo *** pip could not download packages. If the message says CERTIFICATE_VERIFY_FAILED, the org firewall
echo     inspects HTTPS and its root certificate is not trusted by Python. Export that root certificate
echo     from the browser ^(Base-64 .cer/.pem^), save it as server\certs\org-ca.pem and run this file again.
echo     Or copy a "wheels" folder made with server\make_wheels_offline.bat on a PC with open internet.
pause
exit /b 1
:err
echo *** install failed - see message above ***
pause
exit /b 1

:trypy
REM Sets PYEXE=%1 if it is a usable 64-bit Python 3.12-3.14.
if "%~1"=="" exit /b 1
if not exist "%~1" exit /b 1
echo "%~1" | find /i "WindowsApps" >nul && exit /b 1
"%~1" -c "import struct,sys; sys.exit(0 if sys.version_info[:2] in ((3,12),(3,13),(3,14)) and struct.calcsize('P')==8 else 1)" >nul 2>nul || exit /b 1
set "PYEXE=%~1"
exit /b 0
