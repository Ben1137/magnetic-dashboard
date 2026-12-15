@echo off
REM Nightly backup of the geomag database (scheduled by install_server.bat). Keeps 30 days.
cd /d %~dp0..
if not exist backups mkdir backups
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd"') do set D=%%i
REM password: put a line  localhost:5432:geomag:geomag_admin:PASSWORD  in %APPDATA%\postgresql\pgpass.conf of the SYSTEM/backup user
call "%~dp0pg_bin.bat" || exit /b 1
"%PGBIN%\pg_dump.exe" -h localhost -U geomag_admin -Fc -f backups\geomag_%D%.dump geomag
forfiles /p backups /m *.dump /d -30 /c "cmd /c del @path" 2>nul
