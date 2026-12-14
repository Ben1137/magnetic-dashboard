@echo off
chcp 65001 >nul
REM Run as administrator. Returns the dashboard to "this server only" (login settings are kept).
cd /d %~dp0..
set PYTHONPATH=%CD%\backend
.venv\Scripts\python.exe -m core.netsetup close
for /f "tokens=2 delims== " %%p in ('findstr /r /c:"^port *=" config.ini') do set PORT=%%p
if "%PORT%"=="" set PORT=8501
netsh advfirewall firewall delete rule name="GeoMag dashboard %PORT%" >nul 2>nul
netsh advfirewall firewall delete rule name="GeoMag dashboard 8501" >nul 2>nul
echo Done. Restart run_dashboard.bat.
pause
