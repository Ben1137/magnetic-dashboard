@echo off
REM Nightly backup of the geomag database (scheduled by install_server.bat). Keeps 30 days.
cd /d %~dp0..
if not exist backups mkdir backups
REM Full path: on some servers System32\WindowsPowerShell is not on PATH.
set "PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%PS%" set "PS=powershell"
set D=
for /f %%i in ('"%PS%" -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmm"') do set D=%%i
if not defined D set D=%RANDOM%
REM password: put a line  localhost:5432:geomag:geomag_admin:PASSWORD  in %APPDATA%\postgresql\pgpass.conf of the SYSTEM/backup user
call "%~dp0pg_bin.bat" || exit /b 1
"%PGBIN%\pg_dump.exe" -h localhost -U geomag_admin -Fc -f backups\geomag_%D%.dump geomag
forfiles /p backups /m *.dump /d -30 /c "cmd /c del @path" 2>nul
