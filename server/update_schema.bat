@echo off
chcp 65001 >nul
REM =====================================================================
REM  Adds the tables/columns a new dashboard version needs (safe to repeat; nothing is deleted).
REM  Run once on the server (geophyse1) after copying a new version, before run_dashboard.bat.
REM  The dashboard shows an orange "database tables need an update" banner until this is done.
REM =====================================================================
cd /d %~dp0..
call server\pg_bin.bat || (pause & exit /b 1)
set PSQL="%PGBIN%\psql.exe"
echo Backup first...
call server\backup_db.bat
echo Updating tables (schema geomag) - enter the password of geomag_admin when asked
%PSQL% -h localhost -U geomag_admin -d geomag -v ON_ERROR_STOP=1 -q -f backend\db\schema.sql || goto :err
%PSQL% -h localhost -U geomag_admin -d geomag -q -c "GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA geomag TO geomag_app; GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA geomag TO geomag_app; GRANT SELECT ON ALL TABLES IN SCHEMA geomag TO geomag_read;" || goto :err
echo.
echo Done. Start the dashboard with run_dashboard.bat
pause
exit /b 0
:err
echo *** update failed - see the message above (nothing was deleted) ***
pause
exit /b 1
