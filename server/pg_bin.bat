@echo off
REM Finds the PostgreSQL bin folder and puts it in PGBIN (used by install_server.bat and backup_db.bat).
REM Order: PGBIN already set -> newest of PostgreSQL 19,18,17,16,15,14 under Program Files.
REM To force a folder:  set PGBIN=D:\PostgreSQL\19\bin  before calling.
if defined PGBIN if exist "%PGBIN%\psql.exe" exit /b 0
set "PGBIN="
for %%v in (19 18 17 16 15 14) do (
  if not defined PGBIN if exist "%ProgramFiles%\PostgreSQL\%%v\bin\psql.exe" set "PGBIN=%ProgramFiles%\PostgreSQL\%%v\bin"
)
if not defined PGBIN (
  echo *** PostgreSQL not found under "%ProgramFiles%\PostgreSQL" - set PGBIN to its bin folder
  exit /b 1
)
exit /b 0
