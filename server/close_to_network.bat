@echo off
chcp 65001 >nul
REM Run as administrator. Returns the dashboard to "this server only".
cd /d %~dp0..
set PYTHONPATH=%CD%\backend
for /f "tokens=2 delims== " %%p in ('findstr /r /c:"^port *=" config.ini') do set PORT=%%p
if "%PORT%"=="" set PORT=8501
.venv\Scripts\python.exe -m core.netsetup close
netsh advfirewall firewall delete rule name="GeoMag dashboard %PORT%" >nul 2>nul
echo Done. Restart run_dashboard.bat.
pause
